"""Gate 4 (extra, D-017) · a run never overspends: refused up front, paused mid-run, resumable."""

from __future__ import annotations

import asyncio

import pytest
import respx
from support.llm import GOOD, LLM_URL, completion

from flagtown.core.errors import FlagTownError
from flagtown.flags.fake_gateway import FakeGateway
from flagtown.flags.gateway import GatewayRegistry
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo


def manager_for(settings) -> RunManager:
    gateways = {}

    def factory(env, _settings):
        gateways.setdefault(env, FakeGateway(env))
        return gateways[env]

    manager = RunManager(
        settings,
        repo=Repo(make_engine(settings.database_url)),
        gateways=GatewayRegistry(settings, factory=factory),
        stats_interval_s=0.05,
    )

    async def no_sleep(_seconds: float) -> None:
        return None

    manager.llm.sleep = no_sleep
    return manager


def test_a_run_whose_estimate_exceeds_the_daily_budget_is_refused(settings_factory) -> None:
    settings = settings_factory(LLM_DAILY_TOKEN_BUDGET="5000")
    manager = manager_for(settings)
    with pytest.raises(FlagTownError, match="tokens") as excinfo:
        asyncio.run(manager.start("development", 20, "live"))
    assert excinfo.value.code == "budget_exceeded"
    assert manager.repo.list_runs() == []


@respx.mock
def test_running_out_mid_run_pauses_and_resume_finishes_every_citizen(settings_factory) -> None:
    settings = settings_factory(LLM_DAILY_TOKEN_BUDGET="9000")  # 6 citizens fit the estimate…
    # a ₹15 cutting chai: c0001–c0006 can all afford it, so no budget repair is involved (D-028)
    affordable = dict(GOOD, items=["cutting_chai"])
    respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion(affordable, total=2000))
    manager = manager_for(settings)

    async def first():
        run = await manager.start("development", 6, "live", spawn_interval_ms=20)
        await manager.wait(run.run_id)
        return run

    run = asyncio.run(first())  # …but real calls cost 2000 each, so the budget runs out
    assert run.status == "paused"
    done = [o for o in manager.repo.outcomes(run.run_id) if o.status == "decided"]
    assert 0 < len(done) < 6
    assert manager.repo.tokens_used_today() <= 9000

    manager.settings.llm_daily_token_budget = 100_000
    manager.llm.budget.daily_limit = 100_000

    async def second():
        resumed = await manager.resume(run.run_id)
        await manager.wait(resumed.run_id)
        return resumed

    resumed = asyncio.run(second())
    assert resumed.run_id == run.run_id and resumed.status == "completed"
    outcomes = manager.repo.outcomes(run.run_id)
    assert sorted(o.citizen_id for o in outcomes) == [f"c{i:04d}" for i in range(1, 7)]
    assert all(o.status == "decided" for o in outcomes)  # the budget-hit citizen was retried
    events = (manager.recording_path(run.run_id)).read_text().splitlines()
    assert sum('"run.started"' in line for line in events) == 2  # original + resume


def test_tokens_used_today_counts_stored_usage(settings) -> None:
    manager = manager_for(settings)
    assert manager.repo.tokens_used_today() == 0


@respx.mock
def test_run_json_records_both_prompt_hashes_and_resume_checks_the_fingerprint(
    settings_factory,
) -> None:
    """D-024: a paused run resumes only if its citizens would be sent byte-identical prompts."""
    import json

    from flagtown.core.errors import IntegrityError

    settings = settings_factory(LLM_DAILY_TOKEN_BUDGET="9000")
    respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion(GOOD, total=2000))
    manager = manager_for(settings)

    async def first():
        run = await manager.start("development", 6, "live", spawn_interval_ms=20)
        await manager.wait(run.run_id)
        return run

    run = asyncio.run(first())
    assert run.status == "paused"
    meta_path = manager.recording_path(run.run_id).parent / "run.json"
    meta = json.loads(meta_path.read_text())
    assert meta["prompt_sha256"] == run.decider.prompt_sha256
    assert meta["prompt_render_sha256"] == manager.prompt_render_sha256
    assert len(meta["prompt_render_sha256"]) == 64

    manager.settings.llm_daily_token_budget = 100_000
    manager.llm.budget.daily_limit = 100_000
    meta["prompt_render_sha256"] = "0" * 64  # as if the persona card had been reworded since
    meta_path.write_text(json.dumps(meta))
    with pytest.raises(IntegrityError, match="differently worded"):
        asyncio.run(manager.resume(run.run_id))
    meta_path.unlink()  # no record at all can't be verified either
    with pytest.raises(IntegrityError, match="differently worded"):
        asyncio.run(manager.resume(run.run_id))
