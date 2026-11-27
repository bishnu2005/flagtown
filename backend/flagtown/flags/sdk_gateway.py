"""SdkGateway: the real Flagsmith Python SDK behind the FlagsmithGateway Protocol (B8).

Verified against the installed `flagsmith==6.7.0` (D-003, D-012):
- `Flagsmith(environment_key, enable_events=True, event_processor_config=...)`, with remote
  evaluation. Experiments need it, so local evaluation is never enabled here.
- `get_experiment_flag(feature_name, identifier, traits)` sets the traits, resolves the
  variation and records the exposure, all in one call.
- `track_event(event, identifier=, value=)` records the conversion. `flush_events()` blocks until
  every buffered event is delivered or dropped. `close()` must run at shutdown, or buffered
  events are lost.
The SDK is synchronous, so every call runs in a worker thread.

No dropped events (D-016): the SDK's `max_buffer_items` is a hard cap. An event that arrives
while the previous batch is still being posted pushes the oldest event out of the buffer,
and that event is lost. So each event-producing call holds a lock, and the gateway waits for
`flush_events()` before the next event is tracked. With FLAGSMITH_EVENTS_MAX_BUFFER=1, the
buffer then never holds more than the event being sent.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Sequence
from typing import Any

import httpx
import structlog
from flagsmith import EventProcessorConfig, Flagsmith
from flagsmith.flagsmith import DEFAULT_API_URL
from flagsmith.models import Flag

from flagtown.config import FlagsmithEnv, Settings
from flagtown.core.errors import ConfigError
from flagtown.flags.gateway import (
    VARIANTS,
    Assignment,
    ExclusionReason,
    FestivalBanner,
    MenuFlags,
    Traits,
)

log = structlog.get_logger("flagtown.flags.sdk")


def server_key(environment: FlagsmithEnv, settings: Settings) -> str:
    secret = settings.flagsmith_env_key(environment)
    if secret is None:
        raise ConfigError(
            f"FLAGSMITH_ENV_KEY_{environment.upper()} is not set. Create a server-side "
            f"environment key for {environment.capitalize()} in Flagsmith (MT-04) and add it to .env."
        )
    return secret.get_secret_value()


class SdkGateway:
    def __init__(self, environment: FlagsmithEnv, settings: Settings) -> None:
        kwargs: dict[str, Any] = {
            "environment_key": server_key(environment, settings),
            "enable_events": True,
            "event_processor_config": EventProcessorConfig(
                max_buffer_items=settings.flagsmith_events_max_buffer
            ),
        }
        if settings.flagsmith_api_url:
            kwargs["api_url"] = settings.flagsmith_api_url
        self.environment = environment
        self._settings = settings
        self._client = Flagsmith(**kwargs)
        self._closed = False
        self._event_lock = threading.Lock()

    def _then_deliver(self, call: Callable[[], Any]) -> Any:
        """Run an event-producing SDK call, then wait until its event is sent (D-016)."""
        with self._event_lock:
            result = call()
            self._client.flush_events()
            return result

    # ------------------------------------------------------------------ reads

    async def get_identity_flags(self, identifier: str, traits: Traits) -> MenuFlags:
        flags = await asyncio.to_thread(self._client.get_identity_flags, identifier, dict(traits))
        return self._menu_flags(flags)

    async def get_experiment_flag(
        self,
        identifier: str,
        traits: Traits,
        *,
        feature: str | None = None,
        variants: Sequence[str] | None = None,
    ) -> Assignment:
        flag = feature or self._settings.flagsmith_experiment_flag
        served = await asyncio.to_thread(
            self._then_deliver,
            lambda: self._client.get_experiment_flag(flag, identifier, dict(traits)),
        )
        return self._assignment(identifier, served, tuple(variants or VARIANTS))

    async def get_environment_flags(self) -> MenuFlags:
        flags = await asyncio.to_thread(self._client.get_environment_flags)
        return self._menu_flags(flags)

    # ------------------------------------------------------------------ events

    async def track_event(self, identifier: str, event: str, value: float | None = None) -> None:
        await asyncio.to_thread(
            self._then_deliver,
            lambda: self._client.track_event(event, identifier=identifier, value=value),
        )

    async def flush(self) -> None:
        if not self._closed:
            await asyncio.to_thread(self._client.flush_events)

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await asyncio.to_thread(self._client.close)

    # ------------------------------------------------------------------ mapping

    def _assignment(
        self, identifier: str, served: Any, variants: tuple[str, ...] = VARIANTS
    ) -> Assignment:
        def excluded(reason: str) -> Assignment:
            flag = served if isinstance(served, Flag) else None
            experiment = flag.experiment if flag else None
            return Assignment(
                identifier=identifier,
                in_experiment=False,
                variant=None,
                variant_key=flag.variant if flag else None,
                experiment_id=experiment.id if experiment else None,
                excluded_reason=reason,
                served_value=None if flag is None or flag.value is None else str(flag.value),
            )

        if not isinstance(served, Flag):
            return excluded(ExclusionReason.FEATURE_NOT_FOUND)
        if not served.enabled:
            return excluded(ExclusionReason.FEATURE_DISABLED)
        if not (served.experiment and served.experiment.in_experiment):
            return excluded(ExclusionReason.NOT_IN_EXPERIMENT)
        if served.variant is None:
            return excluded(ExclusionReason.NO_VARIANT)
        if served.value not in variants:
            log.warning(
                "flags.unknown_variant_value", identifier=identifier, value=str(served.value)
            )
            return excluded(ExclusionReason.UNKNOWN_VALUE)
        return Assignment(
            identifier=identifier,
            in_experiment=True,
            variant=str(served.value),
            variant_key=served.variant,
            experiment_id=served.experiment.id,
            excluded_reason=None,
            served_value=str(served.value),
        )

    def _menu_flags(self, flags: Any) -> MenuFlags:
        def read(name: str) -> Flag | None:
            try:
                found = flags.get_flag(name)
            except Exception:  # missing feature: fall back to defaults; doctor reports it
                return None
            return found if isinstance(found, Flag) else None

        language = read(self._settings.flagsmith_language_flag)
        banner = read(self._settings.flagsmith_festival_flag)
        return MenuFlags(
            menu_language=str(language.value) if language and language.value else "en",
            festival_banner=FestivalBanner(
                enabled=bool(banner and banner.enabled),
                text=str(banner.value) if banner and banner.value else None,
            ),
        )


# ---------------------------------------------------------------------- doctor probes
# Read-only checks for `flagtown doctor`. They never record an exposure or an event:
# events are off, identities are transient, and segment membership comes from Flagsmith's
# own engine over the environment document (local evaluation is used here only, never for
# the experiment itself).


def _probe_client(environment: FlagsmithEnv, settings: Settings, *, local: bool = False) -> Any:
    kwargs: dict[str, Any] = {
        "environment_key": server_key(environment, settings),
        "enable_events": False,
    }
    if local:
        kwargs["enable_local_evaluation"] = True
    if settings.flagsmith_api_url:
        kwargs["api_url"] = settings.flagsmith_api_url
    return Flagsmith(**kwargs)


def environment_document(environment: FlagsmithEnv, settings: Settings) -> dict[str, Any]:
    """The environment document the server key unlocks (it names the environment it belongs to)."""
    base = settings.flagsmith_api_url or DEFAULT_API_URL
    response = httpx.get(
        f"{base.rstrip('/')}/environment-document/",
        headers={"X-Environment-Key": server_key(environment, settings)},
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


def environment_flag_states(
    environment: FlagsmithEnv, settings: Settings
) -> dict[str, tuple[bool, Any]]:
    client = _probe_client(environment, settings)
    try:
        flags = client.get_environment_flags()
        return {name: (flag.enabled, flag.value) for name, flag in flags.flags.items()}
    finally:
        client.close()


def identity_segment_names(
    environment: FlagsmithEnv, settings: Settings, cases: Sequence[tuple[str, dict[str, Any]]]
) -> list[set[str]]:
    client = _probe_client(environment, settings, local=True)
    try:
        return [
            {segment.name for segment in client.get_identity_segments(identifier, traits)}
            for identifier, traits in cases
        ]
    finally:
        client.close()


def probe_menu_language(
    environment: FlagsmithEnv, settings: Settings, cases: Sequence[tuple[str, dict[str, Any]]]
) -> list[str | None]:
    client = _probe_client(environment, settings)
    try:
        values: list[str | None] = []
        for identifier, traits in cases:
            flags = client.get_identity_flags(identifier, traits, transient=True)
            try:
                flag = flags.get_flag(settings.flagsmith_language_flag)
            except Exception:
                values.append(None)
                continue
            values.append(None if flag.value is None else str(flag.value))
        return values
    finally:
        client.close()
