"""D-043: Gemini's free tier allows 500 requests a day per model. Its 429 carries the wait in the
body ("retryDelay": "66126s"), not in a header, so it was taken for a short limit: every
remaining citizen became a permanent error. Now a long wait pauses the run, and a resume
retries citizens the AI never answered. Real failures stay errors."""

from __future__ import annotations

import asyncio

import httpx
import pytest
import respx

from flagtown.agents.llm import BudgetExhausted, LLMClient
from flagtown.sim.runner import never_answered
from flagtown.sim.stats import Outcome

URL = "https://llm.test/v1"
DAILY = [
    {
        "error": {
            "code": 429,
            "message": "You exceeded your current quota.",
            "details": [
                {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
                {"retryDelay": "66126s"},
            ],
        }
    }
]


async def _no_sleep(_seconds: float) -> None:
    return None


@respx.mock
def test_a_daily_quota_429_pauses_instead_of_failing_the_citizen(settings_factory) -> None:
    settings = settings_factory(
        LLM_BASE_URL=URL, LLM_API_KEY="k", LLM_MODEL="m", LLM_PROVIDER="gemini"
    )
    route = respx.post(f"{URL}/chat/completions").mock(return_value=httpx.Response(429, json=DAILY))
    client = LLMClient(settings, sleep=_no_sleep)
    with pytest.raises(BudgetExhausted):
        asyncio.run(client.chat_json([{"role": "user", "content": "hi"}]))
    assert route.call_count == 1, "no point retrying a daily quota"


@respx.mock
def test_a_short_wait_in_the_body_is_still_retried(settings_factory) -> None:
    settings = settings_factory(
        LLM_BASE_URL=URL, LLM_API_KEY="k", LLM_MODEL="m", LLM_PROVIDER="gemini"
    )
    short = [{"error": {"code": 429, "details": [{"retryDelay": "3s"}]}}]
    ok = {"choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 5}}
    route = respx.post(f"{URL}/chat/completions").mock(
        side_effect=[httpx.Response(429, json=short), httpx.Response(200, json=ok)]
    )
    client = LLMClient(settings, sleep=_no_sleep)
    assert asyncio.run(client.chat_json([{"role": "user", "content": "hi"}])).content == "{}"
    assert route.call_count == 2


def outcome(status: str, stage: str | None = None, message: str | None = None) -> Outcome:
    return Outcome(
        citizen_id="c0001", identifier="x", status=status, error_stage=stage, error_message=message
    )


def test_only_citizens_the_ai_never_answered_are_retried() -> None:
    refused = 'LLM unavailable after 4 attempts: 429: [{"error": {"code": 429, "message": "You exceeded your current quota"}}]'
    assert never_answered(outcome("error", "budget", "Today's LLM token budget is used up"))
    assert never_answered(outcome("error", "decide", refused))
    assert not never_answered(outcome("error", "decide", "invalid JSON after 2 repairs"))
    assert not never_answered(
        outcome("error", "decide", "LLM unavailable after 4 attempts: 503: overloaded")
    )
    assert not never_answered(outcome("error", "over_budget", "still over budget after the repair"))
    assert not never_answered(outcome("decided"))
