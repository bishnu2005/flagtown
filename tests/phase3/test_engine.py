"""Gate 3 · the simulation engine with FakeGateway + mock LLM (B12).

A 30-citizen mock run completes, each citizen's events come in order, totals are consistent,
the recording holds every emitted event, and stopping mid-run leaves no orphan tasks.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import pytest

from flagtown.agents.citizen import DecisionError
from flagtown.core.ids import RUN_ID_PATTERN
from flagtown.flags.fake_gateway import FakeGateway
from flagtown.personas.generator import DEFAULT_PATH
from flagtown.sim.runner import RunConflict, RunManager
from flagtown.stall.catalog import cart_value
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo

ORDER_DECIDED = [
    "citizen.spawned",
    "citizen.assigned",
    "citizen.thinking",
    "citizen.decided",
    "citizen.left",
]


def manager_for(settings, **kwargs) -> RunManager:
    engine = make_engine(settings.database_url)
    return RunManager(
        settings, repo=Repo(engine), stats_interval_s=0.05, mock_latency=(0, 0.002), **kwargs
    )


def run_to_end(manager: RunManager, size: int = 30, **kwargs):
    async def main():
        run = await manager.start("development", size, "mock", **kwargs)
        await manager.wait(run.run_id)
        return run

    return asyncio.run(main())


def by_citizen(events: list[dict]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for event in events:
        if event["citizen_id"]:
            grouped[event["citizen_id"]].append(event["type"])
    return grouped


def test_a_30_citizen_mock_run_completes(settings) -> None:
    run = run_to_end(manager_for(settings))
    assert RUN_ID_PATTERN.match(run.run_id)
    assert run.status == "completed"
    types = [e["type"] for e in run.channel.history]
    assert types[0] == "run.started" and types[-1] == "run.completed"
    assert types.count("citizen.left") == 30
    assert "stats.updated" in types
    assert len(manager_for(settings).repo.outcomes(run.run_id)) == 30


def test_each_citizens_events_arrive_in_order(settings) -> None:
    run = run_to_end(manager_for(settings))
    seqs = [e["seq"] for e in run.channel.history]
    assert seqs == list(range(1, len(seqs) + 1))
    grouped = by_citizen(run.channel.history)
    assert len(grouped) == 30
    for citizen_id, types in grouped.items():
        assert types == ORDER_DECIDED, (citizen_id, types)


def test_totals_are_consistent(settings) -> None:
    run = run_to_end(manager_for(settings))
    events = run.channel.history
    assigned = [e for e in events if e["type"] == "citizen.assigned"]
    decided = [e for e in events if e["type"] == "citizen.decided"]
    adds = [e for e in decided if e["data"]["decision"] == "add_to_cart"]
    stats = run.stats()
    exposures = sum(v["exposures"] for v in stats["variants"].values())
    conversions = sum(v["conversions"] for v in stats["variants"].values())
    assert exposures == len(assigned) == len(run.gateway.exposures)
    assert conversions == len(adds) == len(run.gateway.counted_conversions)
    assert 0 < conversions < 30  # the mock makes some citizens leave
    tracked = {c.identifier: c.value for c in run.gateway.counted_conversions}
    for event in adds:
        assert event["data"]["cart_value_inr"] == cart_value(event["data"]["items"])
    assert sorted(tracked.values()) == sorted(e["data"]["cart_value_inr"] for e in adds)


def test_events_jsonl_line_count_equals_emitted_events(settings) -> None:
    run = run_to_end(manager_for(settings))
    recording = Path(settings.runs_dir) / run.run_id / "events.jsonl"
    lines = recording.read_text().splitlines()
    assert len(lines) == run.channel.seq == len(run.channel.history)
    assert [json.loads(line) for line in lines] == run.channel.history


def test_run_json_records_config_and_hashes(settings) -> None:
    run = run_to_end(manager_for(settings), size=5)
    meta = json.loads((Path(settings.runs_dir) / run.run_id / "run.json").read_text())
    persona_sha = hashlib.sha256(DEFAULT_PATH.read_bytes()).hexdigest()
    assert meta["run_id"] == run.run_id
    assert meta["environment"] == "development" and meta["mode"] == "mock"
    assert meta["status"] == "completed"
    assert meta["persona_sha256"] == persona_sha
    assert meta["model"] == "mock-v1"
    assert meta["git_sha"] and meta["started_at"] and meta["ended_at"]
    assert meta["totals"]["citizens"] == 5


def test_identifiers_are_fresh_per_run(settings) -> None:
    manager = manager_for(settings)
    first, second = run_to_end(manager, size=3), run_to_end(manager, size=3)
    ids_1 = set(first.gateway.exposures)
    ids_2 = set(second.gateway.exposures)
    assert ids_1.isdisjoint(ids_2)
    assert all(i.startswith("ft-dev-") and i.endswith(("c0001", "c0002", "c0003")) for i in ids_1)


def test_only_one_active_run_per_environment(settings) -> None:
    manager = manager_for(settings)

    async def main() -> None:
        run = await manager.start("development", 30, "mock", spawn_interval_ms=20)
        with pytest.raises(RunConflict):
            await manager.start("development", 5, "mock")
        await manager.stop(run.run_id)
        await manager.wait(run.run_id)

    asyncio.run(main())


def test_stop_mid_run_ends_stopped_with_no_orphan_tasks(settings) -> None:
    manager = manager_for(settings)

    async def main():
        baseline = {t for t in asyncio.all_tasks() if not t.done()}
        run = await manager.start("development", 30, "mock", spawn_interval_ms=30)
        await asyncio.sleep(0.2)
        await manager.stop(run.run_id)
        await manager.wait(run.run_id)
        await asyncio.sleep(0)
        leftovers = (
            {t for t in asyncio.all_tasks() if not t.done()} - baseline - {asyncio.current_task()}
        )
        return run, leftovers

    run, leftovers = asyncio.run(main())
    assert run.status == "stopped"
    assert leftovers == set()
    grouped = by_citizen(run.channel.history)
    assert 0 < len(grouped) < 30
    assert all(types[-1] == "citizen.left" for types in grouped.values())  # in-flight ones finished
    assert run.channel.history[-1]["type"] == "run.completed"
    assert run.gateway.flush_count >= 1


def test_excluded_citizens_when_the_experiment_is_not_running(settings) -> None:
    manager = manager_for(
        settings, mock_gateway_factory=lambda env: FakeGateway(env, experiment_running=False)
    )
    run = run_to_end(manager, size=8)
    grouped = by_citizen(run.channel.history)
    assert all(
        types == ["citizen.spawned", "citizen.excluded", "citizen.left"]
        for types in grouped.values()
    )
    stats = run.stats()
    assert stats["totals"]["excluded"] == 8
    assert sum(v["conversions"] for v in stats["variants"].values()) == 0


def test_a_decider_failure_is_an_error_never_a_decision(settings) -> None:
    class FlakyDecider:
        model, temperature, prompt_version, prompt_sha256 = "flaky", 0.0, "test", None

        async def decide(self, persona, page, *, identifier):
            raise DecisionError("invalid JSON after 2 repairs")

    manager = manager_for(settings, decider_factory=lambda mode, env, s: FlakyDecider())
    run = run_to_end(manager, size=6)
    grouped = by_citizen(run.channel.history)
    assert all(
        types == ["citizen.spawned", "citizen.assigned", "citizen.error", "citizen.left"]
        for types in grouped.values()
    )
    stats = run.stats()
    assert sum(v["errors"] for v in stats["variants"].values()) == 6
    assert sum(v["conversions"] for v in stats["variants"].values()) == 0
    assert run.gateway.conversions == []
