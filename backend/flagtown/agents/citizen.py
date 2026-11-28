"""The citizen: an LLM reading the page their variant rendered, in character (B11).

`LLMDecider.decide` sends the scenario's citizen prompt and validates the reply against the strict
schema. Then:
- Invalid JSON, or JSON that breaks the schema, gets a repair prompt (at most 2) and then
  becomes an error.
- Unknown item ids are dropped. "add_to_cart" with no valid item gets one repair and then
  becomes an error.
- A cart that costs more than the citizen's budget (priced from the catalog, never by the model)
  gets ONE neutral repair, worded the same for both variants: "That cart costs ₹X but you only
  have ₹Y. Decide again." If it's still over budget, that's an `over_budget` error (D-028).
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
    OverBudgetError,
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
    "OverBudgetError",
    "ReasonTag",
]

MAX_REPAIRS = 2
REPLY_AGAIN = "Reply with ONLY the JSON object."


def budget_repair_message(cart_value: int, budget: int) -> str:
    """The one budget repair, the same words for every citizen and both variants (D-028)."""
    return f"That cart costs ₹{cart_value} but you only have ₹{budget}. Decide again. {REPLY_AGAIN}"


def _problem(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'reply'}: {e['msg']}" for e in exc.errors()
        )[:600]
    return f"not valid JSON ({exc})"[:300]


class LLMDecider:
    prompt_version = PROMPT_VERSION  # the official scenario's; each instance uses its pack's

    def __init__(
        self, settings: Settings, environment: str, client: LLMClient, scenario: Scenario
    ) -> None:
        if not settings.llm_model:
            raise ConfigError(f"LLM_MODEL is not set for {settings.llm_provider} (MT-11).")
        self.model = settings.llm_model
        self.temperature: float | None = settings.llm_temperature
        self.prompt = CitizenPrompt.for_scenario(scenario)  # the pack's own prompt (D-030)
        self.prompt_version = self.prompt.version
        self.prompt_sha256: str | None = self.prompt.sha256
        self._schema = scenario.decision_model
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
        item_repair_used = budget_repair_used = False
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
                choice = self._schema.model_validate(json.loads(reply.content))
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
            budget = persona.traits.budget_inr
            value = self.scenario.cart_value(choice.items)
            if choice.decision == "add_to_cart" and value > budget:
                if budget_repair_used:
                    error = OverBudgetError(
                        f"cart ₹{value} is still over the ₹{budget} budget after one repair"
                    )
                    error.repairs = {
                        "json": repairs,
                        "items": int(item_repair_used),
                        "budget": 1,
                    }
                    raise error
                budget_repair_used = True
                messages = [
                    *messages,
                    {"role": "assistant", "content": reply.content},
                    {"role": "user", "content": budget_repair_message(value, budget)},
                ]
                continue
            return DecisionResult(
                decision=choice,
                latency_ms=int((time.monotonic() - started) * 1000),
                usage={**totals, "model": model, "calls": calls},
                attempts=calls,
                repairs={
                    "json": repairs,
                    "items": int(item_repair_used),
                    "budget": int(budget_repair_used),
                },
            )
