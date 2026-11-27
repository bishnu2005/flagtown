"""Gate 5 · the world-flag poller (B12): banner changes reach the run stream and the recording.

It polls only while a run is active. Every poll is a Flagsmith API request, and an idle
server polling every 3 s would spend about 29,000 requests a day per environment.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import structlog
from support.api import wait_for_status

from flagtown.flags.fake_gateway import FakeGateway
from flagtown.flags.gateway import DEFAULT_BANNER_TEXT
from flagtown.flags.world import WorldPoller
from flagtown.sim.replay import load_events
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo


def env_flag_reads(gateway: FakeGateway) -> int:
    return sum(call.name == "get_environment_flags" for call in gateway.calls)


def test_poller_reports_banner_changes_only() -> None:
    fake = FakeGateway("development")
    changes = []
    poller = WorldPoller(
        "development", fake, 0.01, on_change=lambda old, new: changes.append((old, new))
    )

    async def main() -> None:
        await poller.poll_once()
        await poller.poll_once()  # same state again: no change
        fake.set_festival_banner(True)
        await poller.poll_once()
        await poller.poll_once()
        fake.set_festival_banner(True, "🎉 New text")
        await poller.poll_once()

    asyncio.run(main())
    assert [(o.festival_banner.enabled, n.festival_banner.enabled) for o, n in changes] == [
        (False, True),
        (True, True),
    ]
    assert changes[1][1].festival_banner.text == "🎉 New text"
    assert poller.changes == 2
    assert poller.state is not None and poller.state.to_json()["festival_banner"] == {
        "enabled": True,
        "text": "🎉 New text",
    }


def test_poller_survives_gateway_errors() -> None:
    class Flaky(FakeGateway):
        failures = 2

        async def get_environment_flags(self):
            if self.failures:
                self.failures -= 1
                raise ConnectionError("Flagsmith unreachable")
            return await super().get_environment_flags()

    fake = Flaky("development")
    changes = []
    poller = WorldPoller("development", fake, 0.01, on_change=lambda old, new: changes.append(new))

    async def main() -> None:
        poller.start()
        await asyncio.sleep(0.15)
        fake.set_festival_banner(True)
        await asyncio.sleep(0.15)
        await poller.stop()

    asyncio.run(main())
    assert fake.failures == 0 and len(changes) == 1 and changes[0].festival_banner.enabled


def test_change_outside_development_warns() -> None:
    fake = FakeGateway("production")
    poller = WorldPoller("production", fake, 0.01)

    async def main() -> None:
        await poller.poll_once()
        fake.set_festival_banner(True)
        await poller.poll_once()

    with structlog.testing.capture_logs() as logs:
        asyncio.run(main())
    warnings = [e for e in logs if e["log_level"] == "warning"]
    assert [e["event"] for e in warnings] == ["world.banner_changed_outside_development"]
    assert warnings[0]["environment"] == "production"


def manager_for(settings) -> RunManager:
    return RunManager(
        settings,
        repo=Repo(make_engine(settings.database_url)),
        stats_interval_s=0.2,
        mock_latency=(0.01, 0.02),
    )


def test_run_streams_and_records_world_flags_changed(settings_factory) -> None:
    settings = settings_factory(WORLD_POLL_INTERVAL_S="0.05", SIM_SPAWN_INTERVAL_MS="40")
    manager = manager_for(settings)

    async def main():
        run = await manager.start("development", 15, "mock")
        await asyncio.sleep(0.25)
        run.gateway.set_festival_banner(True)  # the run's own (fake) Flagsmith flips the flag
        await manager.wait(run.run_id)
        return run

    run = asyncio.run(main())
    assert run.status == "completed"
    folder = Path(settings.runs_dir) / run.run_id
    events = load_events(folder / "events.jsonl")
    changed = [e for e in events if e["type"] == "world.flags_changed"]
    assert len(changed) == 1
    assert changed[0]["data"] == {"festival_banner": {"enabled": True, "text": DEFAULT_BANNER_TEXT}}
    assert changed[0]["citizen_id"] is None and changed[0]["run_id"] == run.run_id
    meta = json.loads((folder / "run.json").read_text())
    assert meta["world"]["initial"]["festival_banner"]["enabled"] is False
    assert [c["festival_banner"]["enabled"] for c in meta["world"]["changes"]] == [True]
    # citizens who arrived after the flip saw the banner on their page, earlier ones didn't
    seen = [o.banner_text for o in sorted(run.outcomes, key=lambda o: o.citizen_id)]
    assert seen[0] is None and seen[-1] == DEFAULT_BANNER_TEXT
    assert env_flag_reads(run.gateway) >= 2


def test_no_polling_without_an_active_run(settings_factory, make_client, fakes) -> None:
    client = make_client(settings_factory(WORLD_POLL_INTERVAL_S="0.05"))
    time.sleep(0.4)
    assert client.get("/api/health").status_code == 200
    assert all(env_flag_reads(fake) == 0 for fake in fakes.values())


def test_get_world_is_cached_for_one_interval(settings_factory, make_client, fakes) -> None:
    client = make_client(settings_factory(WORLD_POLL_INTERVAL_S="0.3"))
    first = client.get("/api/world?environment=development").json()
    second = client.get("/api/world?environment=development").json()
    assert first == second and env_flag_reads(fakes["development"]) == 1
    time.sleep(0.4)
    fakes["development"].set_festival_banner(True)
    third = client.get("/api/world?environment=development").json()
    assert env_flag_reads(fakes["development"]) == 2
    assert third["festival_banner"]["enabled"] is True and third["updated_at"] > first["updated_at"]


def test_get_world_uses_the_active_runs_poller(settings_factory, make_client, fakes) -> None:
    client = make_client(
        settings_factory(WORLD_POLL_INTERVAL_S="0.05", SIM_SPAWN_INTERVAL_MS="100")
    )
    run_id = client.post(
        "/api/runs", json={"environment": "development", "population_size": 20, "mode": "mock"}
    ).json()["run_id"]
    run = client.app.state.runs.get(run_id)
    run.gateway.set_festival_banner(True)  # the run's Flagsmith, not the registry's
    deadline = time.monotonic() + 5
    while not client.get("/api/world?environment=development").json()["festival_banner"]["enabled"]:
        assert time.monotonic() < deadline, "the run's poller never reported the flip"
        time.sleep(0.05)
    assert env_flag_reads(fakes.get("development", FakeGateway())) == 0
    client.post(f"/api/runs/{run_id}/stop")
    wait_for_status(client, run_id, ("stopped", "completed"))
