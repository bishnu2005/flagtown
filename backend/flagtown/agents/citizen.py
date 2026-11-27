"""The citizen: an LLM reading the page their variant rendered, in character (B11).

`LLMDecider.decide` sends the citizen_v1 prompt and validates the reply against the strict
schema. Then:
- Invalid JSON, or JSON that breaks the schema, gets a repair prompt (at most 2) and then
  becomes an error.
- Unknown item ids are dropped. "add_to_cart" with no valid item gets one repair and then
  becomes an error.
- The cart value is never taken from the model; the engine computes it from the catalog.
Errors are never turned into decisions. Each result carries the model, token usage and number
of attempts. The prompt's version and sha256 are on the decider.
"""

from __future__ import annotations

import json
import time

from pydantic import ValidationError

from flagtown.agents.citizen_schema import (
    REASON_TAGS,
    CitizenDecision,
    Decider,
    DecisionError,
    DecisionResult,
    ReasonTag,
)
from flagtown.agents.llm import LLMClient
from flagtown.agents.prompt import PROMPT_VERSION, CitizenPrompt
from flagtown.config import Settings
from flagtown.core.errors import ConfigError
from flagtown.core.scenario import RenderedPage, Scenario
from flagtown.personas.schema import Persona

__all__ = [
    "REASON_TAGS",
    "CitizenDecision",
    "Decider",
    "DecisionError",
    "DecisionResult",
    "LLMDecider",
    "ReasonTag",
]

MAX_REPAIRS = 2


def _problem(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'reply'}: {e['msg']}" for e in exc.errors()
        )[:600]
    return f"not valid JSON ({exc})"[:300]


class LLMDecider:
    prompt_version = PROMPT_VERSION

    def __init__(
        self, settings: Settings, environment: str, client: LLMClient, scenario: Scenario
    ) -> None:
        if not settings.llm_model:
            raise ConfigError(f"LLM_MODEL is not set for {settings.llm_provider} (MT-11).")
        self.model = settings.llm_model
        self.temperature: float | None = settings.llm_temperature
        self.prompt = CitizenPrompt.load()
        self.prompt_sha256: str | None = self.prompt.sha256
        self.environment = environment
        self.client = client
        self.scenario = scenario

    async def decide(
        self, persona: Persona, page: RenderedPage, *, identifier: str
    ) -> DecisionResult:
        messages = self.prompt.messages(persona, page)
        totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        started = time.monotonic()
        calls = repairs = 0
        item_repair_used = False
        model = self.model
        while True:
            reply = await self.client.chat_json(
                messages, allow_fallback=self.environment == "development"
            )
            calls += 1
            model = reply.model
            for key in totals:
                totals[key] += reply.usage.get(key, 0)
            try:
                choice = CitizenDecision.model_validate(json.loads(reply.content))
            except (json.JSONDecodeError, ValidationError, TypeError) as exc:
                if repairs >= MAX_REPAIRS:
                    raise DecisionError(
                        f"invalid reply after {MAX_REPAIRS} repairs: {_problem(exc)}"
                    ) from None
                repairs += 1
                messages = [
                    *messages,
                    {"role": "assistant", "content": reply.content},
                    {
                        "role": "user",
                        "content": (
                            f"That reply can't be used: {_problem(exc)}. Reply again with ONLY "
                            "the JSON object, following the schema exactly."
                        ),
                    },
                ]
                continue
            items = [i for i in choice.items if i in self.scenario.item_ids]
            if choice.decision == "add_to_cart" and not items:
                if item_repair_used:
                    raise DecisionError(
                        "add_to_cart with no valid catalog items, even after a repair"
                    )
                item_repair_used = True
                messages = [
                    *messages,
                    {"role": "assistant", "content": reply.content},
                    {
                        "role": "user",
                        "content": (
                            "Your items must be ids from the item id list (for example "
                            f"{sorted(self.scenario.item_ids)[0]}). Reply again with ONLY the JSON object."
                        ),
                    },
                ]
                continue
            choice = choice.model_copy(
                update={"items": items if choice.decision == "add_to_cart" else []}
            )
            return DecisionResult(
                decision=choice,
                latency_ms=int((time.monotonic() - started) * 1000),
                usage={**totals, "model": model, "calls": calls},
                attempts=calls,
            )
