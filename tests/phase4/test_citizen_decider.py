"""Gate 4 · the LLM citizen (B11): validation, repair, error path, metadata, cart value.

The LLM endpoint is respx-mocked, so no tokens are spent. Errors never become decisions.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import re

import httpx
import pytest
import respx
from support.llm import GOOD, LLM_URL, completion

from flagtown.agents.citizen import DecisionError, LLMDecider
from flagtown.agents.llm import LLMClient
from flagtown.agents.prompt import PROMPT_VERSION, CitizenPrompt
from flagtown.core.errors import IntegrityError
from flagtown.flags.fake_gateway import FakeGateway
from flagtown.flags.gateway import GatewayRegistry
from flagtown.personas.generator import generate
from flagtown.sim.runner import RunManager
from flagtown.stall.catalog import cart_value
from flagtown.stall.scenario import KULHAD_CORNER
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo

PERSON = generate(seed=42)[0]
PAGE = KULHAD_CORNER.render("combo_first", language="en", banner_text=None, network="4g")


def decider(settings) -> LLMDecider:
    async def no_sleep(_):
        return None

    return LLMDecider(settings, "development", LLMClient(settings, sleep=no_sleep), KULHAD_CORNER)


def decide(settings):
    return asyncio.run(decider(settings).decide(PERSON, PAGE, identifier="ft-dev-test-c0001"))


@respx.mock
def test_a_valid_reply_becomes_a_decision_with_metadata(settings) -> None:
    respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion(GOOD, total=640))
    d = decider(settings)
    result = asyncio.run(d.decide(PERSON, PAGE, identifier="ft-dev-test-c0001"))
    assert result.decision.decision == "add_to_cart"
    assert result.decision.items == ["combo_chai_samosa"]
    assert result.attempts == 1 and result.usage["total_tokens"] == 640
    assert d.model == "test-model" and d.temperature == settings.llm_temperature
    assert d.prompt_version == PROMPT_VERSION
    assert d.prompt_sha256 == CitizenPrompt.load().sha256
    assert result.latency_ms >= 0


@respx.mock
def test_invalid_json_is_repaired_then_accepted(settings) -> None:
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        side_effect=[completion("Sure! I'd buy the combo."), completion(GOOD)]
    )
    result = decide(settings)
    assert result.attempts == 2 and result.decision.decision == "add_to_cart"
    second = json.loads(route.calls[1].request.content)["messages"]
    assert second[-2]["role"] == "assistant" and "Sure!" in second[-2]["content"]
    assert second[-1]["role"] == "user" and "JSON" in second[-1]["content"]


@respx.mock
def test_invalid_json_after_two_repairs_is_an_error(settings) -> None:
    route = respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion("not json"))
    with pytest.raises(DecisionError, match="after 2 repairs"):
        decide(settings)
    assert route.call_count == 3  # first try + 2 repairs


@respx.mock
def test_a_schema_violation_triggers_a_repair(settings) -> None:
    too_long = dict(GOOD, final_thought=" ".join(["word"] * 25))
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        side_effect=[completion(too_long), completion(GOOD)]
    )
    assert decide(settings).attempts == 2
    assert "18 words" in json.loads(route.calls[1].request.content)["messages"][-1]["content"]


@respx.mock
def test_unknown_reason_tags_and_confidence_out_of_range_are_rejected(settings) -> None:
    bad = dict(GOOD, reason_tags=["vibes"], confidence=7)
    respx.post(f"{LLM_URL}/chat/completions").mock(side_effect=[completion(bad), completion(GOOD)])
    assert decide(settings).attempts == 2


@respx.mock
def test_unknown_items_are_dropped(settings) -> None:
    reply = dict(GOOD, items=["samosa", "pizza", "cutting_chai"])
    respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion(reply))
    assert decide(settings).decision.items == ["samosa", "cutting_chai"]


@respx.mock
def test_add_to_cart_with_no_valid_items_gets_one_repair_then_errors(settings) -> None:
    reply = dict(GOOD, items=["pizza"])
    route = respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion(reply))
    with pytest.raises(DecisionError, match="no valid catalog items"):
        decide(settings)
    assert route.call_count == 2


@respx.mock
def test_leave_never_carries_items(settings) -> None:
    reply = dict(GOOD, decision="leave", items=["samosa"], reason_tags=["no_time"])
    respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion(reply))
    assert decide(settings).decision.items == []


def test_live_mode_with_the_mock_provider_is_refused_outside_development(settings_factory) -> None:
    settings = settings_factory(LLM_PROVIDER="mock")
    manager = RunManager(
        settings,
        repo=Repo(make_engine(settings.database_url)),
        gateways=GatewayRegistry(settings, factory=lambda env, s: FakeGateway(env)),
    )
    for environment in ("production", "calibration"):
        with pytest.raises(IntegrityError):
            asyncio.run(manager.start(environment, 3, "live"))


@respx.mock
def test_an_llm_run_records_server_side_cart_values_and_metadata(settings) -> None:
    calls = itertools.count()

    def reply(request):
        # alternate add / leave as before; an add picks a cart the citizen can afford (D-028),
        # always with the unknown "pizza" that must be dropped
        card = json.loads(request.content)["messages"][1]["content"]
        budget = int(re.search(r"You have ₹(\d+) on you", card).group(1))
        if next(calls) % 2 or budget < 15:
            return completion(
                dict(GOOD, decision="leave", items=[], reason_tags=["no_time"]), total=500
            )
        items = ["cutting_chai", "samosa", "pizza"] if budget >= 30 else ["cutting_chai", "pizza"]
        return completion(dict(GOOD, items=items), total=500)

    respx.post(f"{LLM_URL}/chat/completions").mock(side_effect=reply)
    manager = RunManager(
        settings,
        repo=Repo(make_engine(settings.database_url)),
        gateways=GatewayRegistry(settings, factory=lambda env, s: FakeGateway(env)),
        stats_interval_s=0.05,
    )

    async def main():
        run = await manager.start("development", 10, "live", spawn_interval_ms=1)
        await manager.wait(run.run_id)
        return run

    run = asyncio.run(main())
    assert run.status == "completed"
    decided = [e for e in run.channel.history if e["type"] == "citizen.decided"]
    for event in decided:
        assert event["data"]["cart_value_inr"] == cart_value(event["data"]["items"])
        assert "pizza" not in event["data"]["items"]
    stored = manager.repo.outcomes(run.run_id)
    assert all(o.model == "test-model" and o.prompt_version == PROMPT_VERSION for o in stored)
    assert all(o.prompt_sha256 == CitizenPrompt.load().sha256 and o.snapshot_sha256 for o in stored)
    assert all(o.usage and o.usage["total_tokens"] == 500 for o in stored)
    assert all(
        o.temperature == settings.llm_temperature and o.latency_ms is not None for o in stored
    )
    assert len(run.gateway.counted_conversions) == sum(
        e["data"]["decision"] == "add_to_cart" for e in decided
    )


@respx.mock
def test_a_provider_failure_after_retries_is_a_citizen_error(settings) -> None:
    respx.post(f"{LLM_URL}/chat/completions").mock(return_value=httpx.Response(500, json={}))
    manager = RunManager(
        settings,
        repo=Repo(make_engine(settings.database_url)),
        gateways=GatewayRegistry(settings, factory=lambda env, s: FakeGateway(env)),
        stats_interval_s=0.05,
    )
    manager.llm.sleep = _no_sleep

    async def main():
        run = await manager.start("development", 2, "live", spawn_interval_ms=1)
        await manager.wait(run.run_id)
        return run

    run = asyncio.run(main())
    assert {o.status for o in run.outcomes} == {"error"}
    assert all(o.error_stage == "decide" for o in run.outcomes)


async def _no_sleep(_seconds: float) -> None:
    return None
