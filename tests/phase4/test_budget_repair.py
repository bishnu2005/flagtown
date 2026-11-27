"""Gate 4 (D-028) · a cart over the citizen's budget gets ONE neutral repair, then becomes an error.

The repair is worded the same way for both variants:
"That cart costs ₹X but you only have ₹Y. Decide again."
A cart still over budget afterwards is an `over_budget` error, never a decision, and no
add_to_cart event is sent. Repairs and errors are counted per variant.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path

import respx
from support.llm import GOOD, LLM_URL, completion

from flagtown.agents.citizen import LLMDecider, OverBudgetError, budget_repair_message
from flagtown.agents.citizen_schema import CitizenDecision, DecisionResult
from flagtown.agents.llm import LLMClient
from flagtown.flags.fake_gateway import FakeGateway
from flagtown.flags.gateway import GatewayRegistry
from flagtown.personas.generator import generate
from flagtown.sim.runner import RunManager
from flagtown.sim.stats import compute_stats
from flagtown.stall.scenario import KULHAD_CORNER
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo

PEOPLE = generate(seed=42)
POOR = next(p for p in PEOPLE if p.traits.budget_inr == 20)  # can't afford the ₹30 combo
OVER = {**GOOD, "items": ["combo_chai_samosa"]}  # ₹30
WITHIN = {**GOOD, "items": ["cutting_chai"], "final_thought": "Just a cutting chai then."}  # ₹15


def page(variant: str):
    return KULHAD_CORNER.render(variant, language="en", banner_text=None, network="4g")


def decider(settings) -> LLMDecider:
    async def no_sleep(_):
        return None

    return LLMDecider(settings, "development", LLMClient(settings, sleep=no_sleep), KULHAD_CORNER)


@respx.mock
def test_one_neutral_repair_then_a_decision_within_budget(settings) -> None:
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        side_effect=[completion(OVER), completion(WITHIN)]
    )
    result = asyncio.run(decider(settings).decide(POOR, page("combo_first"), identifier="ft-x"))
    assert result.decision.items == ["cutting_chai"]
    assert result.repairs == {"json": 0, "items": 0, "budget": 1}
    sent = json.loads(route.calls[1].request.content)["messages"][-1]["content"]
    assert (
        sent
        == "That cart costs ₹30 but you only have ₹20. Decide again. Reply with ONLY the JSON object."
    )
    assert sent == budget_repair_message(30, 20)


@respx.mock
def test_the_repair_is_identical_for_both_variants(settings) -> None:
    sent = {}
    for variant in ("a_la_carte", "combo_first"):
        route = respx.post(f"{LLM_URL}/chat/completions").mock(
            side_effect=[completion(OVER), completion(WITHIN)]
        )
        asyncio.run(decider(settings).decide(POOR, page(variant), identifier="ft-x"))
        sent[variant] = json.loads(route.calls[1].request.content)["messages"][-1]["content"]
    assert sent["a_la_carte"] == sent["combo_first"]


@respx.mock
def test_still_over_budget_after_the_repair_is_an_error(settings) -> None:
    route = respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion(OVER))
    try:
        asyncio.run(decider(settings).decide(POOR, page("combo_first"), identifier="ft-x"))
    except OverBudgetError as exc:
        assert exc.code == "over_budget" and exc.repairs["budget"] == 1
    else:
        raise AssertionError("an over-budget cart after the repair must raise")
    assert route.call_count == 2  # exactly one repair, never more


class StubDecider:
    """A decider that ignores budgets (no repair ability): the engine's guard must catch it."""

    model, temperature, prompt_version, prompt_sha256 = "stub", None, "stub", None

    async def decide(self, persona, page, *, identifier):
        return DecisionResult(CitizenDecision.model_validate(OVER), latency_ms=1)


def run_with(settings, decider_factory, size: int = 12):
    gateways: dict[str, FakeGateway] = {}

    def factory(env, _settings):
        gateways.setdefault(env, FakeGateway(env))
        return gateways[env]

    manager = RunManager(
        settings,
        repo=Repo(make_engine(settings.database_url)),
        gateways=GatewayRegistry(settings, factory=factory),
        decider_factory=decider_factory,
        stats_interval_s=0.05,
    )

    async def main():
        run = await manager.start("development", size, "live", spawn_interval_ms=1)
        await manager.wait(run.run_id)
        return run

    return manager, asyncio.run(main()), gateways


def test_the_engine_turns_any_over_budget_cart_into_an_error(settings) -> None:
    manager, run, gateways = run_with(settings, lambda *a: StubDecider())
    poor = {p.citizen_id for p in manager.people[:12] if p.traits.budget_inr < 30}
    assert poor  # some of the first 12 can't afford ₹30
    for o in run.outcomes:
        if o.citizen_id in poor:
            assert o.status == "error" and o.error_stage == "over_budget" and not o.tracked
        else:
            assert o.status == "decided" and o.decision == "add_to_cart"
    tracked = {c.identifier for c in gateways["development"].conversions}
    assert tracked == {o.identifier for o in run.outcomes if o.status == "decided"}


@respx.mock
def test_repairs_and_errors_are_counted_per_variant_and_stored(settings) -> None:
    respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion(OVER))
    manager, run, _ = run_with(settings, None, size=12)  # the real LLM decider, mocked endpoint
    stored = {o.citizen_id: o for o in manager.repo.outcomes(run.run_id)}
    poor = [o for o in run.outcomes if o.status == "error" and o.error_stage == "over_budget"]
    assert poor and all(
        stored[o.citizen_id].repairs == {"json": 0, "items": 0, "budget": 1} for o in poor
    )
    stats = compute_stats(run.outcomes, budgets=manager.budgets)
    for variant in ("a_la_carte", "combo_first"):
        mine = [o for o in poor if o.variant == variant]
        assert stats["quality"]["over_budget_errors"][variant] == len(mine)
        assert stats["quality"]["budget_repairs"][variant] == len(mine)  # each got one repair
        assert stats["variants"][variant]["errors"] == len(mine)


def test_an_older_database_gets_the_new_column(tmp_path: Path) -> None:
    db = tmp_path / "old.db"
    with sqlite3.connect(db) as conn:  # a decisions table from before D-028
        conn.execute(
            "CREATE TABLE decisions (id INTEGER PRIMARY KEY, run_id TEXT, citizen_id TEXT)"
        )
    make_engine(f"sqlite:///{db}")
    with sqlite3.connect(db) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(decisions)")}
    assert "repairs_json" in columns
