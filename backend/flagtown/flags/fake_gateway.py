"""FakeGateway: an in-memory Flagsmith for tests and offline runs (B8).

- **Deterministic 50/50 bucketing**: sha256 of `<flag>:<identifier>`, so the same identity
  always gets the same variant, in every process (it never uses Python's randomised `hash()`).
- It mirrors the Flagsmith rules the engine depends on: exposures dedupe per identity (the
  first variant counts), conversions count only after an exposure, and `hindi_readers`
  (preferred_language = hi) gets the `hi` menu-language override.
- It records every call, so tests can check exactly what the engine did.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from flagtown.config import FlagsmithEnv
from flagtown.flags.gateway import (
    CONTROL_KEY,
    CONTROL_VALUE,
    DEFAULT_BANNER_TEXT,
    TREATMENT_VALUE,
    Assignment,
    ExclusionReason,
    FestivalBanner,
    MenuFlags,
    Traits,
)


@dataclass(frozen=True)
class Call:
    name: str
    identifier: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Conversion:
    identifier: str
    event: str
    value: float | None


class FakeGateway:
    def __init__(
        self,
        environment: FlagsmithEnv = "development",
        *,
        experiment_flag: str = "stall_menu_layout",
        experiment_running: bool = True,
        experiment_id: int = 1,
        festival_banner: FestivalBanner | None = None,
    ) -> None:
        self.environment = environment
        self.experiment_flag = experiment_flag
        self.experiment_running = experiment_running
        self.experiment_id = experiment_id
        self.festival_banner = festival_banner or FestivalBanner(False, DEFAULT_BANNER_TEXT)
        self.calls: list[Call] = []
        self.traits: dict[str, dict[str, Any]] = {}
        self.exposures: dict[str, str] = {}  # identifier -> first variation key seen
        self.conversions: list[Conversion] = []
        self.counted_conversions: list[Conversion] = []
        self.flush_count = 0
        self.closed = False

    def bucket(
        self, identifier: str, feature: str | None = None, variants: Sequence[str] | None = None
    ) -> str:
        control, treatment = tuple(variants or (CONTROL_VALUE, TREATMENT_VALUE))
        flag = feature or self.experiment_flag
        digest = hashlib.sha256(f"{flag}:{identifier}".encode()).digest()
        return control if int.from_bytes(digest[:8], "big") % 100 < 50 else treatment

    def set_festival_banner(self, enabled: bool, text: str | None = DEFAULT_BANNER_TEXT) -> None:
        self.festival_banner = FestivalBanner(enabled, text)

    def _remember(self, identifier: str, traits: Traits) -> None:
        self.traits.setdefault(identifier, {}).update(traits)

    async def get_identity_flags(self, identifier: str, traits: Traits) -> MenuFlags:
        self.calls.append(Call("get_identity_flags", identifier, {"traits": dict(traits)}))
        self._remember(identifier, traits)
        language = "hi" if self.traits[identifier].get("preferred_language") == "hi" else "en"
        return MenuFlags(language, self.festival_banner)

    async def get_experiment_flag(
        self,
        identifier: str,
        traits: Traits,
        *,
        feature: str | None = None,
        variants: Sequence[str] | None = None,
    ) -> Assignment:
        self.calls.append(Call("get_experiment_flag", identifier, {"traits": dict(traits)}))
        self._remember(identifier, traits)
        control = tuple(variants or (CONTROL_VALUE, TREATMENT_VALUE))[0]
        if not self.experiment_running:
            return Assignment(
                identifier,
                False,
                None,
                None,
                None,
                ExclusionReason.NOT_IN_EXPERIMENT,
                control,
            )
        variant = self.bucket(identifier, feature, variants)
        key = CONTROL_KEY if variant == control else variant
        self.exposures.setdefault(identifier, key)
        return Assignment(identifier, True, variant, key, self.experiment_id, None, variant)

    async def track_event(self, identifier: str, event: str, value: float | None = None) -> None:
        self.calls.append(Call("track_event", identifier, {"event": event, "value": value}))
        if self.closed:
            return  # like the SDK: events tracked after close are not sent
        conversion = Conversion(identifier, event, value)
        self.conversions.append(conversion)
        if identifier in self.exposures:
            self.counted_conversions.append(conversion)

    async def get_environment_flags(self) -> MenuFlags:
        self.calls.append(Call("get_environment_flags"))
        return MenuFlags("en", self.festival_banner)

    async def flush(self) -> None:
        self.calls.append(Call("flush"))
        self.flush_count += 1

    async def close(self) -> None:
        self.calls.append(Call("close"))
        self.closed = True
