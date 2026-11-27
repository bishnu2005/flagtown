"""The FlagsmithGateway Protocol (B8): the one way the rest of FlagTown talks to Flagsmith.

There are two implementations:
- `SdkGateway`: the real Flagsmith Python SDK (remote evaluation, events on).
- `FakeGateway`: in-memory and deterministic, for tests and offline runs.

The methods are async. The SDK's blocking calls run in a worker thread (`asyncio.to_thread`),
so the event loop never stalls. There's one gateway per environment, created lazily and
reused, and the app flushes and closes them all on shutdown so no buffered event is lost.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import structlog

from flagtown.config import FlagsmithEnv, Settings

log = structlog.get_logger("flagtown.flags")

TraitValue = str | int | float | bool | None
Traits = Mapping[str, TraitValue]

# The official scenario's layouts (scenarios/kulhad_corner). Other packs pass their own variants
# to get_experiment_flag.
CONTROL_VALUE = "a_la_carte"  # the flag's own value is the control
TREATMENT_VALUE = "combo_first"
VARIANTS: tuple[str, ...] = (CONTROL_VALUE, TREATMENT_VALUE)
CONTROL_KEY = "control"  # Flagsmith reserves this variation key for the flag's own value
DEFAULT_BANNER_TEXT = "🪔 Diwali special — free elaichi upgrade"


class ExclusionReason:
    """Why an identity got no variant. The first four mirror the SDK's own skip reasons."""

    FEATURE_NOT_FOUND = "feature_not_found"
    FEATURE_DISABLED = "feature_disabled"
    NOT_IN_EXPERIMENT = "not_in_running_experiment"
    NO_VARIANT = "no_variant"
    UNKNOWN_VALUE = "unknown_variant_value"  # enrolled, but the value isn't one of our layouts


@dataclass(frozen=True)
class Assignment:
    """The outcome of `get_experiment_flag` for one identity (and the exposure it recorded)."""

    identifier: str
    in_experiment: bool
    variant: str | None  # our layout, "a_la_carte" or "combo_first"; None when excluded
    variant_key: (
        str | None
    )  # Flagsmith's variation key ("control", "combo_first"), the exposure value
    experiment_id: int | None
    excluded_reason: str | None
    served_value: str | None  # the raw flag value, for diagnostics


@dataclass(frozen=True)
class FestivalBanner:
    enabled: bool
    text: str | None


@dataclass(frozen=True)
class MenuFlags:
    """The non-experiment flags that shape the page: language (B8 override) and banner."""

    menu_language: str
    festival_banner: FestivalBanner


@runtime_checkable
class FlagsmithGateway(Protocol):
    environment: FlagsmithEnv

    async def get_identity_flags(self, identifier: str, traits: Traits) -> MenuFlags:
        """Upsert the identity's traits and read its menu flags. Records no exposure."""
        ...

    async def get_experiment_flag(
        self,
        identifier: str,
        traits: Traits,
        *,
        feature: str | None = None,
        variants: Sequence[str] | None = None,
    ) -> Assignment:
        """Resolve the experiment flag and record the exposure, in one call.

        `feature` and `variants` come from the run's scenario pack (D-030). When they're left
        out, the configured experiment flag and the official scenario's layouts are used.
        """
        ...

    async def track_event(self, identifier: str, event: str, value: float | None = None) -> None:
        """Record a conversion event for the same identifier as the exposure."""
        ...

    async def get_environment_flags(self) -> MenuFlags:
        """Environment defaults, with no identity (for the world-flag poller)."""
        ...

    async def flush(self) -> None:
        """Send every buffered event now, and return once they're delivered or dropped."""
        ...

    async def close(self) -> None:
        """Stop background work after sending what's buffered. Safe to call twice."""
        ...


GatewayFactory = Callable[[FlagsmithEnv, Settings], FlagsmithGateway]


def sdk_factory(environment: FlagsmithEnv, settings: Settings) -> FlagsmithGateway:
    from flagtown.flags.sdk_gateway import SdkGateway

    return SdkGateway(environment, settings)


class GatewayRegistry:
    """One gateway per environment, created on first use and reused (B8)."""

    def __init__(self, settings: Settings, factory: GatewayFactory | None = None) -> None:
        self._settings = settings
        self._factory = factory or sdk_factory
        self._gateways: dict[FlagsmithEnv, FlagsmithGateway] = {}

    def get(self, environment: FlagsmithEnv) -> FlagsmithGateway:
        if environment not in self._gateways:
            self._gateways[environment] = self._factory(environment, self._settings)
        return self._gateways[environment]

    async def close_all(self) -> None:
        """Flush, then close, every gateway. Called on app shutdown and at the end of CLI runs."""
        for environment, gateway in list(self._gateways.items()):
            try:
                await gateway.flush()
            except Exception:  # keep going: the next close() still sends what it can
                log.exception("flags.flush_failed", environment=environment)
            finally:
                await gateway.close()
                log.info("flags.gateway_closed", environment=environment)
        self._gateways.clear()
