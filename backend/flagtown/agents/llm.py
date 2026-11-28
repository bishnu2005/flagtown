"""The LLM client (B11, D-017): OpenAI-compatible, careful with limits, never overspends.

- **One request** = `POST {base_url}/chat/completions` in JSON mode
  (`response_format={"type":"json_object"}`), the OpenAI-compatible protocol Groq, OpenRouter
  and Ollama all speak. It's sent with httpx directly (D-022): openai 3.60 routes its requests
  through `httpx2`, which respx can't intercept, and Gate 4 requires respx-mocked tests.
- **Retries** on 429, 5xx, timeouts and connection errors: exponential backoff with jitter,
  at most 4 attempts, never shorter than the provider's `Retry-After`.
- **Limits**: a semaphore (LLM_CONCURRENCY), plus one 60 s window counting requests
  (LLM_MAX_RPM) and tokens (LLM_MAX_TPM). Groq's free tier is limited by tokens per minute.
- **Keys**: LLM_API_KEY, then _2 and _3. A 429 asking us to wait more than a minute means that
  key's daily allowance is used up. We move to the next key (same provider, same model), and
  the switch is logged.
- **Fallback provider** (LLM_FALLBACK_*): only when the caller allows it, i.e. dev/test runs.
  The official run is pinned to one model (A6).
- **Budget**: `TokenBudget` reserves an estimate before each call and refuses a call that
  could push today's spend past LLM_DAILY_TOKEN_BUDGET. That raises `BudgetExhausted`, and
  the run manager then pauses the run instead of crashing it.
"""

from __future__ import annotations

import asyncio
import random
import re
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
import structlog
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt

from flagtown.config import Settings
from flagtown.core.errors import ConfigError, FlagTownError
from flagtown.core.redact import mask_secrets

log = structlog.get_logger("flagtown.llm")

PRESET_BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://localhost:11434/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
}
MAX_ATTEMPTS = 4
LONG_WAIT_S = 60.0  # a 429 asking for longer than this means the key's daily allowance is gone
WINDOW_S = 60.0


class BudgetExhausted(FlagTownError):
    """No allowance left (our daily budget, or every key's provider limit). Runs pause on it."""

    code = "budget_exhausted"
    status_code = 429


class LLMError(FlagTownError):
    code = "llm_error"
    status_code = 502


class _Transient(Exception):
    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class _KeyExhausted(Exception):
    pass


@dataclass
class LLMResponse:
    content: str
    usage: dict[str, int]
    model: str
    latency_ms: int
    attempts: int
    key_index: int
    rate_limits: dict[str, str] = field(default_factory=dict)


class TokenBudget:
    """Today's token allowance. Reserve before a call, settle with the real usage after."""

    def __init__(self, daily_limit: int | None, used_today: Callable[[], int]) -> None:
        self.daily_limit = daily_limit
        self._used_today = used_today
        self._base = used_today()
        self.spent = 0
        self.reserved = 0

    def refresh(self) -> None:
        self._base, self.spent, self.reserved = self._used_today(), 0, 0

    def remaining(self) -> int | None:
        if self.daily_limit is None:
            return None
        return max(0, self.daily_limit - self._base - self.spent - self.reserved)

    def check(self, estimate: int) -> None:
        if self.daily_limit is None:
            return
        if self._base + self.spent + self.reserved + estimate > self.daily_limit:
            raise BudgetExhausted(
                f"Today's LLM token budget is used up ({self._base + self.spent:,} of "
                f"{self.daily_limit:,} tokens spent, LLM_DAILY_TOKEN_BUDGET). The run pauses; "
                "resume it later or raise the budget."
            )

    def reserve(self, estimate: int) -> int:
        self.check(estimate)
        self.reserved += estimate
        return estimate

    def settle(self, reserved: int, actual: int) -> None:
        self.reserved = max(0, self.reserved - reserved)
        self.spent += actual

    def release(self, reserved: int) -> None:
        self.reserved = max(0, self.reserved - reserved)

    def spend(self, tokens: int) -> None:
        self.spent += tokens


@dataclass
class _Target:
    client: httpx.AsyncClient
    model: str
    key_index: int  # 0.. for main keys, -1 for the fallback provider


class _Window:
    """Requests and tokens in the last 60 s, shared by every call of this client."""

    def __init__(self) -> None:
        self.entries: deque[list[float]] = deque()  # [timestamp, tokens]

    def prune(self, now: float) -> None:
        while self.entries and now - self.entries[0][0] >= WINDOW_S:
            self.entries.popleft()


class LLMClient:
    def __init__(
        self,
        settings: Settings,
        *,
        budget: TokenBudget | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.settings = settings
        self.budget = budget or TokenBudget(None, lambda: 0)
        self.sleep = sleep
        self.clock = clock
        self._semaphore = asyncio.Semaphore(settings.llm_concurrency)
        self._window = _Window()
        self._exhausted: set[int] = set()
        self._clients: dict[int, httpx.AsyncClient] = {}
        self._avg_tokens: float | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def _bind_loop(self) -> None:
        """httpx clients and the semaphore belong to one event loop. A new loop gets fresh ones.

        The server runs one loop for its whole life. Tests and CLI commands may call
        `asyncio.run` more than once with the same client, and an old loop's pooled
        connections can't be reused in a new one.
        """
        loop = asyncio.get_running_loop()
        if loop is not self._loop:
            self._loop = loop
            self._clients = {}
            self._semaphore = asyncio.Semaphore(self.settings.llm_concurrency)

    # ------------------------------------------------------------------ targets

    def _client(self, index: int, base_url: str, key: str) -> httpx.AsyncClient:
        if index not in self._clients:
            self._clients[index] = httpx.AsyncClient(
                base_url=base_url.rstrip("/") + "/",
                headers={"Authorization": f"Bearer {key}"},
                timeout=self.settings.llm_timeout_s,
            )
        return self._clients[index]

    async def aclose(self) -> None:
        for client in self._clients.values():
            await client.aclose()
        self._clients.clear()

    def _targets(self, allow_fallback: bool) -> list[_Target]:
        s = self.settings
        if not s.llm_model:
            raise ConfigError(f"LLM_MODEL is not set for {s.llm_provider} (MT-11).")
        keys = s.llm_keys or (["ollama"] if s.llm_provider == "ollama" else [])
        if not keys:
            raise ConfigError(f"LLM_API_KEY is not set for {s.llm_provider} (MT-11).")
        targets = [
            _Target(self._client(i, s.llm_base_url, key), s.llm_model, i)
            for i, key in enumerate(keys)
            if i not in self._exhausted
        ]
        if allow_fallback and s.llm_fallback_base_url and s.llm_fallback_model:
            key = s.llm_fallback_api_key.get_secret_value() if s.llm_fallback_api_key else "none"
            targets.append(
                _Target(self._client(-1, s.llm_fallback_base_url, key), s.llm_fallback_model, -1)
            )
        return targets

    # ------------------------------------------------------------------ limits

    def _estimate(self, messages: list[dict[str, str]], max_tokens: int) -> int:
        static = sum(len(m["content"]) for m in messages) // 4 + max_tokens
        return int(max(static, self._avg_tokens or 0))

    async def _acquire(self, estimate: int) -> list[float]:
        s = self.settings
        while True:
            now = self.clock()
            self._window.prune(now)
            used = sum(e[1] for e in self._window.entries)
            fits_tokens = not self._window.entries or used + estimate <= s.llm_max_tpm
            if len(self._window.entries) < s.llm_max_rpm and fits_tokens:
                entry = [now, float(estimate)]
                self._window.entries.append(entry)
                return entry
            wait = self._window.entries[0][0] + WINDOW_S - now
            await self.sleep(max(wait, 0.05))

    # ------------------------------------------------------------------ calls

    @staticmethod
    def _retry_after(response: httpx.Response) -> float | None:
        headers = response.headers
        for name, scale in (("retry-after-ms", 0.001), ("retry-after", 1.0)):
            value = headers.get(name)
            if value:
                try:
                    return float(value) * scale
                except ValueError:
                    continue
        # Gemini sends the wait in the body instead: {"error": {"details": [{"retryDelay":
        # "66126s"}, …]}} (a list or an object). A daily quota gives hours (D-043).
        match = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', response.text or "")
        if match:
            return float(match.group(1))
        if re.search(r"PerDay", response.text or ""):
            return LONG_WAIT_S + 1  # a per-day quota: waiting won't help today
        return None

    def _wait(self, retry_state: Any) -> float:
        exc = retry_state.outcome.exception() if retry_state.outcome else None
        backoff = min(20.0, 2 ** (retry_state.attempt_number - 1)) + random.uniform(0, 1)
        retry_after = getattr(exc, "retry_after", None) or 0.0
        return max(retry_after, backoff)

    async def _call(
        self,
        target: _Target,
        messages: list[dict[str, str]],
        max_tokens: int,
        temperature: float,
        estimate: int,
    ) -> LLMResponse:
        attempts = 0

        async def once() -> LLMResponse:
            nonlocal attempts
            attempts += 1
            entry = await self._acquire(estimate)
            started = self.clock()
            body = {
                "model": target.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
            }
            if self.settings.llm_reasoning_effort is not None:  # thinking models (Gemini, D-040)
                body["reasoning_effort"] = self.settings.llm_reasoning_effort
            try:
                response = await target.client.post("chat/completions", json=body)
            except httpx.TransportError as exc:  # timeouts, refused or dropped connections
                raise _Transient(f"{type(exc).__name__}: {mask_secrets(str(exc))[:200]}") from exc
            status = response.status_code
            if status >= 400:
                detail = mask_secrets(response.text[:300])
                if status == 429:
                    retry_after = self._retry_after(response)
                    if retry_after is not None and retry_after > LONG_WAIT_S:
                        raise _KeyExhausted(f"429 (retry after {retry_after:.0f}s): {detail}")
                    raise _Transient(f"429: {detail}", retry_after)
                if status >= 500:
                    raise _Transient(f"{status}: {detail}")
                raise LLMError(
                    f"{status} from the LLM: {detail}"
                )  # 400/401/404: retrying won't help
            try:
                completion = response.json()
                content = completion["choices"][0]["message"]["content"] or ""
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                detail = mask_secrets(response.text[:300])
                raise _Transient(f"malformed response from the LLM: {detail}") from exc
            usage = completion.get("usage") or {}
            usage_dict = {
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "total_tokens": int(usage.get("total_tokens") or 0),
            }
            entry[1] = float(usage_dict["total_tokens"] or estimate)
            total = usage_dict["total_tokens"]
            if total:
                self._avg_tokens = (
                    total if self._avg_tokens is None else 0.8 * self._avg_tokens + 0.2 * total
                )
            return LLMResponse(
                content=content,
                usage=usage_dict,
                model=target.model,
                latency_ms=int((self.clock() - started) * 1000),
                attempts=attempts,
                key_index=target.key_index,
                rate_limits={
                    k: v for k, v in response.headers.items() if k.startswith("x-ratelimit")
                },
            )

        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(MAX_ATTEMPTS),
                wait=self._wait,
                retry=retry_if_exception_type(_Transient),
                sleep=self.sleep,
                reraise=True,
            ):
                with attempt:
                    return await once()
        except _Transient as exc:
            raise LLMError(f"LLM unavailable after {MAX_ATTEMPTS} attempts: {exc}") from exc
        raise LLMError("unreachable")  # pragma: no cover

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
        allow_fallback: bool = False,
    ) -> LLMResponse:
        self._bind_loop()
        max_tokens = max_tokens or self.settings.llm_max_tokens
        temperature = self.settings.llm_temperature if temperature is None else temperature
        estimate = self._estimate(messages, max_tokens)
        reserved = 0
        settled = False
        try:
            async with self._semaphore:
                # Reserve only once this call has its turn (D-038): calls still queued behind
                # the concurrency limit hold no budget, so a long queue can't "use up" the day.
                reserved = self.budget.reserve(estimate)
                for target in self._targets(allow_fallback):
                    try:
                        reply = await self._call(
                            target, messages, max_tokens, temperature, estimate
                        )
                    except _KeyExhausted as exc:
                        if target.key_index >= 0:
                            self._exhausted.add(target.key_index)
                        log.warning(
                            "llm.key_exhausted", key_index=target.key_index, reason=str(exc)[:160]
                        )
                        continue
                    self.budget.settle(reserved, reply.usage["total_tokens"] or estimate)
                    settled = True
                    if target.key_index != 0:
                        log.info("llm.used_backup", key_index=target.key_index, model=target.model)
                    return reply
            raise BudgetExhausted(
                "Every configured LLM key has hit its provider limit for now (429 with a long "
                "Retry-After). The run pauses; resume it when the limit resets or add a key."
            )
        finally:
            if not settled:
                self.budget.release(reserved)


def list_models(settings: Settings, *, timeout: float = 15) -> list[str]:
    """Ids from the provider's OpenAI-compatible `GET /models` (the doctor's LLM ping)."""
    if settings.llm_provider == "mock":
        return ["mock"]
    headers = {}
    if settings.llm_api_key is not None:
        headers["Authorization"] = f"Bearer {settings.llm_api_key.get_secret_value()}"
    elif settings.llm_provider != "ollama":
        raise ConfigError(f"LLM_API_KEY is not set for {settings.llm_provider} (MT-11).")
    response = httpx.get(
        f"{settings.llm_base_url.rstrip('/')}/models", headers=headers, timeout=timeout
    )
    response.raise_for_status()
    ids = (str(model["id"]) for model in response.json().get("data", []))
    return sorted(i.removeprefix("models/") for i in ids)  # Gemini lists "models/<id>" (D-040)


__all__ = ["BudgetExhausted", "LLMClient", "LLMError", "LLMResponse", "TokenBudget", "list_models"]
