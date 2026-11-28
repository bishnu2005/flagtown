"""Gate 4 · the OpenAI-compatible LLM client (B11, D-017), against a respx-mocked endpoint.

Retries on 429/5xx/timeouts with backoff (max 4 attempts), honours Retry-After, enforces
the concurrency, RPM and token-per-minute limits, fails over across keys, and pauses instead
of overspending. No tokens are spent.
"""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
import respx
from support.llm import FAKE_KEY, FAKE_KEY_2, LLM_URL, completion

from flagtown.agents.llm import BudgetExhausted, LLMClient, TokenBudget

MESSAGES = [{"role": "system", "content": "be brief"}, {"role": "user", "content": "hello"}]


class FakeTime:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += max(seconds, 0)


def client_for(settings, **kwargs) -> tuple[LLMClient, FakeTime]:
    fake = FakeTime()
    return LLMClient(settings, sleep=fake.sleep, clock=fake.clock, **kwargs), fake


@respx.mock
def test_json_mode_model_and_limits_are_sent(settings) -> None:
    route = respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion({"ok": True}))
    client, _ = client_for(settings)
    reply = asyncio.run(client.chat_json(MESSAGES))
    body = json.loads(route.calls[0].request.content)
    assert body["response_format"] == {"type": "json_object"}
    assert body["model"] == "test-model"
    assert body["temperature"] == settings.llm_temperature
    assert body["max_tokens"] == settings.llm_max_tokens
    assert route.calls[0].request.headers["authorization"] == f"Bearer {FAKE_KEY}"
    assert reply.content == '{"ok": true}'
    assert reply.usage["total_tokens"] == 120


@respx.mock
def test_a_429_is_retried_with_backoff_honouring_retry_after(settings) -> None:
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        side_effect=[
            httpx.Response(
                429,
                headers={"retry-after": "2"},
                json={
                    "error": {"message": "Rate limit reached (TPM)", "code": "rate_limit_exceeded"}
                },
            ),
            completion({"ok": True}),
        ]
    )
    client, fake = client_for(settings)
    reply = asyncio.run(client.chat_json(MESSAGES))
    assert route.call_count == 2
    assert reply.attempts == 2
    assert any(s >= 2 for s in fake.sleeps), fake.sleeps


@respx.mock
def test_5xx_retries_up_to_4_attempts_then_fails(settings) -> None:
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        return_value=httpx.Response(503, json={"error": {"message": "busy"}})
    )
    client, fake = client_for(settings)
    with pytest.raises(Exception):  # noqa: B017 - the provider error surfaces after the last try
        asyncio.run(client.chat_json(MESSAGES))
    assert route.call_count == 4
    waits = [s for s in fake.sleeps if s > 0]
    assert len(waits) == 3 and waits == sorted(waits)  # exponential backoff between attempts


@respx.mock
def test_timeouts_are_retried(settings) -> None:
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        side_effect=[httpx.ReadTimeout("slow"), completion({"ok": True})]
    )
    client, _ = client_for(settings)
    assert asyncio.run(client.chat_json(MESSAGES)).attempts == 2
    assert route.call_count == 2


@respx.mock
def test_a_400_is_not_retried(settings) -> None:
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        return_value=httpx.Response(400, json={"error": {"message": "bad request"}})
    )
    client, _ = client_for(settings)
    with pytest.raises(Exception):  # noqa: B017
        asyncio.run(client.chat_json(MESSAGES))
    assert route.call_count == 1


@respx.mock
def test_concurrency_never_exceeds_llm_concurrency(settings_factory) -> None:
    settings = settings_factory(LLM_CONCURRENCY="2")
    in_flight = {"now": 0, "max": 0}

    async def slow(request):
        in_flight["now"] += 1
        in_flight["max"] = max(in_flight["max"], in_flight["now"])
        await asyncio.sleep(0.05)
        in_flight["now"] -= 1
        return completion({"ok": True})

    respx.post(f"{LLM_URL}/chat/completions").mock(side_effect=slow)
    client = LLMClient(settings)

    async def many():
        await asyncio.gather(*(client.chat_json(MESSAGES) for _ in range(6)))

    asyncio.run(many())
    assert in_flight["max"] == 2


@respx.mock
def test_rpm_limiter_waits_when_the_minute_is_full(settings_factory) -> None:
    settings = settings_factory(LLM_MAX_RPM="3")
    respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion({"ok": True}))
    client, fake = client_for(settings)

    async def four():
        for _ in range(4):
            await client.chat_json(MESSAGES)

    asyncio.run(four())
    assert any(s >= 59 for s in fake.sleeps), fake.sleeps  # the 4th call waits for the window


@respx.mock
def test_token_per_minute_limiter_waits_when_the_budget_window_is_full(settings_factory) -> None:
    settings = settings_factory(LLM_MAX_TPM="1000")
    respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion({"ok": True}, total=600))
    client, fake = client_for(settings)

    async def two():
        await client.chat_json(MESSAGES)
        await client.chat_json(MESSAGES)

    asyncio.run(two())
    assert any(s >= 50 for s in fake.sleeps), fake.sleeps  # 600 + 600 > 1000 in one minute


@respx.mock
def test_an_exhausted_key_fails_over_to_the_next_key(settings_factory) -> None:
    settings = settings_factory(LLM_API_KEY_2=FAKE_KEY_2)
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        side_effect=[
            httpx.Response(
                429,
                headers={"retry-after": "7200"},
                json={
                    "error": {"message": "Rate limit reached (RPD)", "code": "rate_limit_exceeded"}
                },
            ),
            completion({"ok": True}),
        ]
    )
    client, _ = client_for(settings)
    reply = asyncio.run(client.chat_json(MESSAGES))
    assert route.calls[0].request.headers["authorization"] == f"Bearer {FAKE_KEY}"
    assert route.calls[1].request.headers["authorization"] == f"Bearer {FAKE_KEY_2}"
    assert reply.key_index == 1


@respx.mock
def test_all_keys_exhausted_raises_budget_exhausted(settings_factory) -> None:
    settings = settings_factory(LLM_API_KEY_2=FAKE_KEY_2)
    respx.post(f"{LLM_URL}/chat/completions").mock(
        return_value=httpx.Response(
            429, headers={"retry-after": "7200"}, json={"error": {"message": "daily limit"}}
        )
    )
    client, _ = client_for(settings)
    with pytest.raises(BudgetExhausted):
        asyncio.run(client.chat_json(MESSAGES))


@respx.mock
def test_fallback_provider_is_used_only_when_allowed(settings_factory) -> None:
    settings = settings_factory(
        LLM_FALLBACK_BASE_URL="https://fallback.test/v1",
        LLM_FALLBACK_API_KEY="fb-" + "Kq7" * 8,
        LLM_FALLBACK_MODEL="fallback-model",
    )
    respx.post(f"{LLM_URL}/chat/completions").mock(
        return_value=httpx.Response(
            429, headers={"retry-after": "7200"}, json={"error": {"message": "daily limit"}}
        )
    )
    fallback = respx.post("https://fallback.test/v1/chat/completions").mock(
        return_value=completion({"ok": True})
    )
    client, _ = client_for(settings)
    reply = asyncio.run(client.chat_json(MESSAGES, allow_fallback=True))
    assert reply.model == "fallback-model" and fallback.call_count == 1
    client2, _ = client_for(settings)
    with pytest.raises(BudgetExhausted):  # an official run never switches provider (A6)
        asyncio.run(client2.chat_json(MESSAGES, allow_fallback=False))


def test_budget_refuses_a_call_that_would_overspend() -> None:
    budget = TokenBudget(daily_limit=1000, used_today=lambda: 900)
    budget.check(50)
    with pytest.raises(BudgetExhausted):
        budget.check(200)
    budget.spend(80)
    assert budget.remaining() == 20


def test_no_budget_means_unlimited() -> None:
    budget = TokenBudget(daily_limit=None, used_today=lambda: 10**9)
    budget.check(10**6)
    assert budget.remaining() is None


@respx.mock
def test_calls_waiting_in_the_queue_hold_no_budget(settings_factory) -> None:
    """D-038, seen in the official run: 400 citizens queued behind a few LLM slots each reserved
    their estimate up front, so the queue alone "used up" the day's budget and 3 citizens were
    refused while most of it was unspent. Only calls that have their turn reserve now."""
    settings = settings_factory(LLM_CONCURRENCY="2")

    async def answer_after_a_moment(request):  # a real provider takes time, so calls queue up
        await asyncio.sleep(0.01)
        return completion({"ok": True}, total=10)

    respx.post(f"{LLM_URL}/chat/completions").mock(side_effect=answer_after_a_moment)
    probe, _ = client_for(settings)
    estimate = probe._estimate(MESSAGES, settings.llm_max_tokens)
    budget = TokenBudget(daily_limit=3 * estimate, used_today=lambda: 0)
    client, _ = client_for(settings, budget=budget)

    async def crowd():
        return await asyncio.gather(
            *(client.chat_json(MESSAGES) for _ in range(20)), return_exceptions=True
        )

    results = asyncio.run(crowd())
    refused = [r for r in results if isinstance(r, BudgetExhausted)]
    assert refused == [], f"{len(refused)} of 20 calls refused while queued"
    assert budget.spent == 20 * 10 and budget.reserved == 0


@respx.mock
def test_reasoning_effort_is_sent_only_when_set(settings_factory) -> None:
    """D-040: Gemini 3 models always think; LLM_REASONING_EFFORT keeps it minimal. Unset, the
    request is exactly what Groq got before."""
    route = respx.post(f"{LLM_URL}/chat/completions").mock(return_value=completion({"ok": True}))
    plain, _ = client_for(settings_factory())
    asyncio.run(plain.chat_json(MESSAGES))
    assert "reasoning_effort" not in json.loads(route.calls[0].request.content)
    thinking, _ = client_for(
        settings_factory(LLM_PROVIDER="gemini", LLM_REASONING_EFFORT="minimal")
    )
    asyncio.run(thinking.chat_json(MESSAGES))
    assert json.loads(route.calls[1].request.content)["reasoning_effort"] == "minimal"
