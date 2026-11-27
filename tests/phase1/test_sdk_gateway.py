"""Gate 1 (extra) · SdkGateway adapter logic, offline, against a stub Flagsmith client.

Checks what A4/B8 require of the real gateway: events on, remote evaluation, one
`get_experiment_flag` call carrying the traits, SDK calls off the event loop, flush + close,
and the SDK's four skip reasons mapped to exclusion reasons.
"""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import Any

import pytest
from flagsmith.models import DefaultFlag, ExperimentMetadata, Flag, Flags

from flagtown.config import load_settings
from flagtown.core.errors import ConfigError
from flagtown.flags import sdk_gateway
from flagtown.flags.sdk_gateway import SdkGateway

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"
FAKE_KEY = "ser." + "Tq8Wz3" * 4
EXPERIMENT = ExperimentMetadata(id=7, name="Combo-first menu", in_experiment=True)


def flag(
    name: str,
    value: Any,
    *,
    enabled: bool = True,
    variant: str | None = None,
    experiment: ExperimentMetadata | None = None,
) -> Flag:
    return Flag(
        enabled=enabled,
        value=value,
        feature_id=1,
        feature_name=name,
        variant=variant,
        experiment=experiment,
    )


class StubClient:
    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.threads: list[str] = []
        self.experiment_flag: Flag | DefaultFlag = flag(
            "stall_menu_layout", "combo_first", variant="combo_first", experiment=EXPERIMENT
        )
        self.identity_flags = Flags(
            flags={
                "stall_menu_language": flag("stall_menu_language", "hi"),
                "stall_festival_banner": flag("stall_festival_banner", "Diwali", enabled=False),
            }
        )

    def _record(self, name: str, *args: Any, **kwargs: Any) -> None:
        self.calls.append((name, args, kwargs))
        self.threads.append(threading.current_thread().name)

    def get_identity_flags(self, identifier: str, traits: Any = None, **kwargs: Any) -> Flags:
        self._record("get_identity_flags", identifier, traits, **kwargs)
        return self.identity_flags

    def get_experiment_flag(self, feature_name: str, identifier: str, traits: Any = None) -> Any:
        self._record("get_experiment_flag", feature_name, identifier, traits)
        return self.experiment_flag

    def track_event(
        self,
        event: str,
        identifier: str | None = None,
        value: Any = None,
        traits: Any = None,
        metadata: Any = None,
    ) -> None:
        self._record("track_event", event, identifier, value)

    def get_environment_flags(self) -> Flags:
        self._record("get_environment_flags")
        return self.identity_flags

    def flush_events(self) -> None:
        self._record("flush_events")

    def close(self, timeout_seconds: float = 5) -> None:
        self._record("close")


@pytest.fixture
def settings(clean_env: pytest.MonkeyPatch, tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        ENV_EXAMPLE.read_text().replace(
            "FLAGSMITH_ENV_KEY_DEVELOPMENT=", f"FLAGSMITH_ENV_KEY_DEVELOPMENT={FAKE_KEY}", 1
        )
    )
    return load_settings(env_file=env_file)


@pytest.fixture
def stub(monkeypatch: pytest.MonkeyPatch) -> list[StubClient]:
    made: list[StubClient] = []

    def factory(**kwargs: Any) -> StubClient:
        client = StubClient(**kwargs)
        made.append(client)
        return client

    monkeypatch.setattr(sdk_gateway, "Flagsmith", factory)
    return made


def test_builds_one_remote_evaluation_client_with_events_on(settings, stub) -> None:
    SdkGateway("development", settings)
    assert len(stub) == 1
    kwargs = stub[0].kwargs
    assert kwargs["environment_key"] == FAKE_KEY
    assert kwargs["enable_events"] is True
    assert kwargs["event_processor_config"].max_buffer_items == settings.flagsmith_events_max_buffer
    assert not kwargs.get("enable_local_evaluation")  # experiments need remote evaluation
    assert "api_url" not in kwargs  # blank FLAGSMITH_API_URL = SDK's SaaS default


def test_missing_key_names_the_setting_and_the_task(settings, stub) -> None:
    with pytest.raises(ConfigError, match="FLAGSMITH_ENV_KEY_PRODUCTION") as excinfo:
        SdkGateway("production", settings)
    assert "MT-04" in str(excinfo.value)
    assert stub == []


def test_experiment_flag_is_one_call_carrying_the_traits(settings, stub) -> None:
    gateway = SdkGateway("development", settings)
    traits = {"occupation": "student", "budget_inr": 35}
    asyncio.run(gateway.get_experiment_flag("ft-dev-t1", traits))
    calls = [c for c in stub[0].calls if c[0] == "get_experiment_flag"]
    assert calls == [("get_experiment_flag", ("stall_menu_layout", "ft-dev-t1", traits), {})]


def test_enrolled_flags_map_to_assignments(settings, stub) -> None:
    gateway = SdkGateway("development", settings)
    treated = asyncio.run(gateway.get_experiment_flag("ft-dev-t2", {}))
    assert (treated.variant, treated.variant_key, treated.in_experiment, treated.experiment_id) == (
        "combo_first",
        "combo_first",
        True,
        7,
    )
    stub[0].experiment_flag = flag(
        "stall_menu_layout", "a_la_carte", variant="control", experiment=EXPERIMENT
    )
    control = asyncio.run(gateway.get_experiment_flag("ft-dev-t3", {}))
    assert (control.variant, control.variant_key) == ("a_la_carte", "control")


@pytest.mark.parametrize(
    ("served", "reason"),
    [
        (DefaultFlag(enabled=False, value=None), "feature_not_found"),
        (
            flag("stall_menu_layout", "a_la_carte", enabled=False, experiment=EXPERIMENT),
            "feature_disabled",
        ),
        (flag("stall_menu_layout", "a_la_carte", variant="control"), "not_in_running_experiment"),
        (flag("stall_menu_layout", "a_la_carte", experiment=EXPERIMENT), "no_variant"),
        (
            flag("stall_menu_layout", "neon_menu", variant="neon", experiment=EXPERIMENT),
            "unknown_variant_value",
        ),
    ],
)
def test_each_sdk_skip_reason_becomes_an_exclusion(settings, stub, served, reason) -> None:
    gateway = SdkGateway("development", settings)
    stub[0].experiment_flag = served
    assignment = asyncio.run(gateway.get_experiment_flag("ft-dev-t4", {}))
    assert assignment.in_experiment is False
    assert assignment.variant is None
    assert assignment.excluded_reason == reason


def test_identity_flags_read_language_and_banner(settings, stub) -> None:
    gateway = SdkGateway("development", settings)
    flags = asyncio.run(gateway.get_identity_flags("ft-dev-t5", {"preferred_language": "hi"}))
    assert flags.menu_language == "hi"
    assert (flags.festival_banner.enabled, flags.festival_banner.text) == (False, "Diwali")


def test_track_event_sends_the_name_identifier_and_value(settings, stub) -> None:
    gateway = SdkGateway("development", settings)
    asyncio.run(gateway.track_event("ft-dev-t6", "add_to_cart", value=45))
    assert ("track_event", ("add_to_cart", "ft-dev-t6", 45), {}) in stub[0].calls


def test_sdk_calls_run_off_the_event_loop_thread(settings, stub) -> None:
    gateway = SdkGateway("development", settings)
    loop_thread = threading.current_thread().name
    asyncio.run(gateway.get_experiment_flag("ft-dev-t7", {}))
    assert stub[0].threads and all(name != loop_thread for name in stub[0].threads)


def test_flush_then_close_reach_the_sdk_once(settings, stub) -> None:
    gateway = SdkGateway("development", settings)

    async def shutdown() -> None:
        await gateway.flush()
        await gateway.close()
        await gateway.close()

    asyncio.run(shutdown())
    names = [c[0] for c in stub[0].calls]
    assert names == ["flush_events", "close"]


def test_every_event_is_delivered_before_the_next_is_tracked(settings, stub) -> None:
    # D-016: max_buffer_items is a hard cap, so a burst would drop the oldest events.
    gateway = SdkGateway("development", settings)

    async def visit() -> None:
        await gateway.get_experiment_flag("ft-dev-t8", {})
        await gateway.track_event("ft-dev-t8", "add_to_cart", value=30)

    asyncio.run(visit())
    names = [c[0] for c in stub[0].calls]
    assert names == ["get_experiment_flag", "flush_events", "track_event", "flush_events"]
