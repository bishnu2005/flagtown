"""Gate 5 · LIVE: a real banner flip in Flagsmith Development reaches a run's stream within 10 s.

Per D-021, the test does the flip itself through the Flagsmith CLI. That's a logged
Development change, reverted at the end. It runs a real Development run through the real
SDK gateway, so the poller, the event and the recording are the production code path. The
citizens' decider is a stub that always leaves: no LLM tokens are spent and no conversions are
sent. Their exposures do land in the Development experiment, which is the pipeline-test
experiment. The run's database and recording go to a temp folder, so the user's
data/flagtown.db stays clean.

H1 is the user's own check: toggle the banner in the dashboard while `flagtown world watch`
runs.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from pathlib import Path

import pytest

from flagtown.agents.citizen_schema import CitizenDecision, DecisionResult
from flagtown.config import load_settings
from flagtown.core.errors import FlagTownError
from flagtown.flags.cli_runner import cli_available, set_flag_enabled
from flagtown.flags.gateway import GatewayRegistry
from flagtown.sim.replay import load_events
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo

pytestmark = pytest.mark.live
WAIT_S = 10.0


class AlwaysLeave:
    """A no-LLM decider for this pipeline test only. Every citizen leaves."""

    model = "world-test-stub"
    temperature = None
    prompt_version = "world-test-stub"
    prompt_sha256 = None

    async def decide(self, persona, page, *, identifier):
        return DecisionResult(
            CitizenDecision(
                glance_thought="Just looking.",
                decision="leave",
                items=[],
                final_thought="Not today.",
                reason_tags=["other"],
                confidence=0.5,
            ),
            latency_ms=1,
        )


async def next_change(queue: asyncio.Queue, toggled_at: float) -> dict:
    """The next world.flags_changed event, at most WAIT_S after the toggle was saved."""
    deadline = toggled_at + WAIT_S
    while True:
        remaining = deadline - time.monotonic()
        try:
            if remaining <= 0:
                raise TimeoutError
            event = await asyncio.wait_for(queue.get(), remaining)
        except TimeoutError:
            raise AssertionError(
                f"no world.flags_changed within {WAIT_S:.0f} s of the toggle"
            ) from None
        if event is None:
            raise AssertionError("the run ended before the change arrived")
        if event["type"] == "world.flags_changed":
            return event


def test_banner_flip_in_development_reaches_the_run_stream_within_10_s(tmp_path: Path) -> None:
    settings = load_settings()
    for needed in (
        "flagsmith_env_key_development",
        "flagsmith_admin_api_key",
        "flagsmith_project_id",
    ):
        if not getattr(settings, needed):
            pytest.fail(f"{needed.upper()} is not set: a required live check can't skip")
    if not cli_available():
        pytest.fail("the Flagsmith CLI is not installed (MT-12): a required live check can't skip")
    settings = settings.model_copy(
        update={
            "runs_dir": tmp_path / "runs",
            "database_url": f"sqlite:///{tmp_path / 'flagtown.db'}",
        }
    )
    flag = settings.flagsmith_festival_flag
    registry = GatewayRegistry(settings)
    manager = RunManager(
        settings,
        repo=Repo(make_engine(settings.database_url)),
        gateways=registry,
        decider_factory=lambda mode, env, s: AlwaysLeave(),
    )
    timings: dict[str, float] = {}

    async def main():
        run = await manager.start("development", 6, "live", spawn_interval_ms=8000)
        queue, _ = run.channel.subscribe()
        flipped = False
        before = None
        try:
            for _ in range(100):  # the run's first poll gives the starting state
                if run.world is not None and run.world.state is not None:
                    break
                await asyncio.sleep(0.1)
            assert run.world is not None and run.world.state is not None
            before = run.world.state.festival_banner.enabled

            # The 10 s run from the moment the toggle is saved, i.e. when the CLI returns, as in
            # B13's "I toggle … and world.flags_changed arrives". The CLI's own run time (an
            # Admin API lookup plus its API call) is timed separately and printed.
            cli_started = time.monotonic()
            result = await asyncio.to_thread(
                set_flag_enabled, settings, "development", flag, not before
            )
            toggled_at = time.monotonic()
            timings["cli_flip"] = toggled_at - cli_started
            assert result.ok, result.stderr or result.stdout
            flipped = True
            first = await next_change(queue, toggled_at)
            timings["flip"] = max(0.0, time.monotonic() - toggled_at)
            assert first["data"]["festival_banner"]["enabled"] is (not before)

            cli_started = time.monotonic()
            result = await asyncio.to_thread(
                set_flag_enabled, settings, "development", flag, before
            )
            toggled_at = time.monotonic()
            timings["cli_revert"] = toggled_at - cli_started
            assert result.ok, result.stderr or result.stdout
            flipped = False
            second = await next_change(queue, toggled_at)
            timings["revert"] = max(0.0, time.monotonic() - toggled_at)
            assert second["data"]["festival_banner"]["enabled"] is before
        finally:
            if flipped and before is not None:  # never leave the flag changed
                await asyncio.to_thread(set_flag_enabled, settings, "development", flag, before)
            run.channel.unsubscribe(queue)
            with contextlib.suppress(FlagTownError):  # already finished is fine
                await manager.stop(run.run_id)
            await manager.wait(run.run_id)
            await registry.close_all()
        return run, first, second

    run, first, second = asyncio.run(main())
    assert set(first) == {"seq", "type", "run_id", "ts", "citizen_id", "data"}
    folder = Path(settings.runs_dir) / run.run_id
    recorded = [
        e for e in load_events(folder / "events.jsonl") if e["type"] == "world.flags_changed"
    ]
    assert [e["seq"] for e in recorded] == [first["seq"], second["seq"]]
    meta = json.loads((folder / "run.json").read_text())
    assert len(meta["world"]["changes"]) == 2
    print(
        f"\nflip: CLI {timings['cli_flip']:.1f} s, event {timings['flip']:.1f} s after the toggle · "
        f"revert: CLI {timings['cli_revert']:.1f} s, event {timings['revert']:.1f} s after"
    )
    assert timings["flip"] <= WAIT_S and timings["revert"] <= WAIT_S
