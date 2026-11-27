"""Gate 3 · WebSocket stream (snapshot, then live events) and replay timing (B12, B13)."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from flagtown.core.clock import parse_iso
from flagtown.main import create_app
from flagtown.sim import replay as replay_module
from flagtown.sim.replay import replay_events
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo


def recorded_run(settings, size: int = 10, spawn_interval_ms: int = 80) -> Path:
    manager = RunManager(
        settings,
        repo=Repo(make_engine(settings.database_url)),
        stats_interval_s=0.25,
        mock_latency=(0.01, 0.03),
    )

    async def main():
        run = await manager.start("development", size, "mock", spawn_interval_ms=spawn_interval_ms)
        await manager.wait(run.run_id)
        return run

    run = asyncio.run(main())
    return Path(settings.runs_dir) / run.run_id / "events.jsonl"


def test_ws_client_gets_snapshot_then_live_events(settings_factory) -> None:
    settings = settings_factory(SIM_SPAWN_INTERVAL_MS="40")
    with TestClient(create_app(settings)) as client:
        started = client.post(
            "/api/runs", json={"environment": "development", "population_size": 12, "mode": "mock"}
        )
        assert started.status_code == 201, started.text
        run_id = started.json()["run_id"]
        with client.websocket_connect(f"/ws/runs/{run_id}") as ws:
            snapshot = ws.receive_json()
            assert snapshot["type"] == "snapshot" and snapshot["run_id"] == run_id
            assert {"run", "stats", "decisions"} <= set(snapshot["data"])
            events = []
            while True:
                event = ws.receive_json()
                events.append(event)
                if event["type"] in ("run.completed", "run.failed"):
                    break
        assert events[-1]["type"] == "run.completed"
        assert any(e["type"] == "citizen.decided" for e in events)
        seqs = [e["seq"] for e in events]
        assert seqs == sorted(seqs) and seqs[0] > snapshot["seq"]
        for event in events:
            assert set(event) == {"seq", "type", "run_id", "ts", "citizen_id", "data"}


def test_ws_finished_run_sends_snapshot_then_closes(settings_factory) -> None:
    settings = settings_factory()
    with TestClient(create_app(settings)) as client:
        run_id = client.post(
            "/api/runs", json={"environment": "development", "population_size": 4, "mode": "mock"}
        ).json()["run_id"]
        deadline = time.monotonic() + 20
        while client.get(f"/api/runs/{run_id}").json()["status"] == "running":
            assert time.monotonic() < deadline
            time.sleep(0.05)
        with client.websocket_connect(f"/ws/runs/{run_id}") as ws:
            snapshot = ws.receive_json()
            assert snapshot["type"] == "snapshot"
            assert snapshot["data"]["run"]["status"] == "completed"
            assert snapshot["data"]["stats"]["totals"]["citizens"] == 4
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()


def test_ws_unknown_run_is_refused(settings) -> None:
    with TestClient(create_app(settings)) as client:
        with client.websocket_connect("/ws/runs/run_20261128-0000_dev_zzzz") as ws:
            message = ws.receive_json()
            assert message["type"] == "error"
            assert message["data"]["code"] == "run_not_found"
            with pytest.raises(WebSocketDisconnect) as excinfo:
                ws.receive_json()
        assert excinfo.value.code == 4404


def test_ws_replay_streams_the_recording_in_order(settings) -> None:
    recording = recorded_run(settings, size=5, spawn_interval_ms=10)
    run_id = recording.parent.name
    original = [json.loads(line) for line in recording.read_text().splitlines()]
    with (
        TestClient(create_app(settings)) as client,
        client.websocket_connect(f"/ws/runs/{run_id}?replay=true&speed=8") as ws,
    ):
        received = [ws.receive_json() for _ in original]
    assert received == original


def test_replay_keeps_the_sequence_and_relative_timing_within_10_percent(settings) -> None:
    recording = recorded_run(settings)
    original = [json.loads(line) for line in recording.read_text().splitlines()]
    t0 = parse_iso(original[0]["ts"])
    expected = [(parse_iso(e["ts"]) - t0).total_seconds() / 2 for e in original]
    assert expected[-1] > 0.3  # long enough to measure

    async def collect():
        start = time.monotonic()
        out = []
        async for event in replay_events(recording, speed=2):
            out.append((event, time.monotonic() - start))
        return out

    replayed = asyncio.run(collect())
    assert [e for e, _ in replayed] == original
    for (_, actual), wanted in zip(replayed, expected, strict=True):
        if wanted >= 0.05:  # relative error is meaningful from 50 ms on
            assert abs(actual - wanted) <= 0.10 * wanted, (actual, wanted)


@pytest.mark.parametrize("speed", [0.1, 9, 0])
def test_replay_rejects_speed_outside_0_25_to_8(settings, speed: float) -> None:
    recording = recorded_run(settings, size=2, spawn_interval_ms=5)

    async def first():
        async for event in replay_events(recording, speed=speed):
            return event

    with pytest.raises(ValueError):
        asyncio.run(first())


def test_replay_never_touches_flagsmith_or_the_llm(settings, monkeypatch) -> None:
    recording = recorded_run(settings, size=3, spawn_interval_ms=5)

    def boom(*args, **kwargs):
        raise AssertionError("replay must not call Flagsmith or the LLM")

    from flagtown.agents.mock import MockDecider
    from flagtown.flags.fake_gateway import FakeGateway
    from flagtown.flags.sdk_gateway import SdkGateway

    for cls in (FakeGateway, SdkGateway):
        for name in ("get_identity_flags", "get_experiment_flag", "track_event"):
            monkeypatch.setattr(cls, name, boom)
    monkeypatch.setattr(MockDecider, "decide", boom)
    assert not hasattr(replay_module, "FlagsmithGateway")

    async def count() -> int:
        return len([e async for e in replay_events(recording, speed=8)])

    assert asyncio.run(count()) == len(recording.read_text().splitlines())
