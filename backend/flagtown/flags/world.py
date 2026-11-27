"""World flags (B12): the festival banner, watched while a run is active.

- `WorldPoller` reads one environment's flags (no identity) every WORLD_POLL_INTERVAL_S. When
  `stall_festival_banner` changes, it calls `on_change(old, new)`. The run manager turns that
  into a `world.flags_changed` event on the run's stream, so the town UI shows the flip live
  and a replay shows it again. The change is also recorded in run.json.
- It polls **only while a run is active**. Every poll is a Flagsmith API request, and an idle
  server polling every 3 s would make about 29,000 requests a day per environment.
- The banner is a Development-only demo (B8). A change anywhere else is logged as a warning,
  and Gate 7 checks that the official run's recording has none.
- `WorldService` answers GET /api/world. During a run it serves the run's poller state. With
  no run active, it does one read, cached for one poll interval.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

import structlog

from flagtown.core.clock import iso_now
from flagtown.flags.gateway import FestivalBanner, FlagsmithGateway, GatewayRegistry, MenuFlags

log = structlog.get_logger("flagtown.world")


@dataclass(frozen=True)
class WorldState:
    environment: str
    festival_banner: FestivalBanner
    menu_language_default: str
    updated_at: str  # when this state was first seen

    def banner_json(self) -> dict[str, Any]:
        return {"enabled": self.festival_banner.enabled, "text": self.festival_banner.text}

    def to_json(self) -> dict[str, Any]:
        return {
            "environment": self.environment,
            "festival_banner": self.banner_json(),
            "menu_language_default": self.menu_language_default,
            "updated_at": self.updated_at,
        }

    def same_as(self, other: WorldState) -> bool:
        return (self.festival_banner, self.menu_language_default) == (
            other.festival_banner,
            other.menu_language_default,
        )


def state_from(environment: str, flags: MenuFlags) -> WorldState:
    return WorldState(environment, flags.festival_banner, flags.menu_language, iso_now())


ChangeHandler = Callable[[WorldState, WorldState], None]


class WorldPoller:
    def __init__(
        self,
        environment: str,
        gateway: FlagsmithGateway,
        interval_s: float,
        on_change: ChangeHandler | None = None,
    ) -> None:
        self.environment = environment
        self.gateway = gateway
        self.interval_s = interval_s
        self.on_change = on_change
        self.state: WorldState | None = None
        self.initial: WorldState | None = None
        self.changes = 0
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    async def poll_once(self) -> WorldState:
        """Read the flags once. A banner change calls `on_change`; a language change is just kept."""
        async with self._lock:
            new = state_from(self.environment, await self.gateway.get_environment_flags())
            old = self.state
            if old is None:
                self.state = self.initial = new
                return new
            if old.same_as(new):
                return old
            self.state = new
            if new.festival_banner == old.festival_banner:
                return new  # only the default language moved: no banner event
            self.changes += 1
            if self.environment != "development":
                log.warning(
                    "world.banner_changed_outside_development",
                    environment=self.environment,
                    enabled=new.festival_banner.enabled,
                    text=new.festival_banner.text,
                )
            else:
                log.info("world.banner_changed", environment=self.environment, **new.banner_json())
            if self.on_change is not None:
                self.on_change(old, new)
            return new

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(self.interval_s)
            try:
                await self.poll_once()
            except Exception as exc:  # a failed read is retried next interval; the run goes on
                log.warning(
                    "world.poll_failed", environment=self.environment, error=type(exc).__name__
                )

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop(), name=f"world:{self.environment}")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None


class WorldService:
    """GET /api/world: the active run's poller if there is one, else one cached read."""

    def __init__(
        self,
        gateways: GatewayRegistry,
        interval_s: float,
        active_poller: Callable[[str], WorldPoller | None],
    ) -> None:
        self.gateways = gateways
        self.interval_s = interval_s
        self.active_poller = active_poller
        self._cache: dict[str, tuple[float, WorldState]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def current(self, environment: str) -> WorldState:
        poller = self.active_poller(environment)
        if poller is not None:
            return poller.state or await poller.poll_once()
        lock = self._locks.setdefault(environment, asyncio.Lock())
        async with lock:
            cached = self._cache.get(environment)
            if cached is not None and time.monotonic() - cached[0] < self.interval_s:
                return cached[1]
            flags = await self.gateways.get(environment).get_environment_flags()  # type: ignore[arg-type]
            state = state_from(environment, flags)
            if cached is not None and cached[1].same_as(state):
                state = replace(state, updated_at=cached[1].updated_at)
            self._cache[environment] = (time.monotonic(), state)
            return state
