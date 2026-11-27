"""The citizen's decision (B11): strict schema, result wrapper, and the Decider interface.

Phase 3 uses the mock decider (agents/mock.py). Phase 4 adds the LLM decider, with the
`citizen-v2` prompt, repair and retries. Both return a `DecisionResult` that holds a validated
`CitizenDecision`. A failure raises `DecisionError`, and the engine records it as an error,
never as a decision.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from typing import Any, Literal, Protocol, get_args

from pydantic import BaseModel, ConfigDict, Field, create_model, field_validator

from flagtown.core.errors import FlagTownError
from flagtown.core.scenario import RenderedPage
from flagtown.personas.schema import Persona

ReasonTag = Literal[
    "fits_budget",
    "over_budget",
    "easy_choice",
    "too_many_choices",
    "good_value",
    "poor_value",
    "not_hungry",
    "wants_coffee",
    "no_time",
    "slow_page",
    "liked_item",
    "felt_pushy",
    "unclear_menu",
    "language_friendly",
    "curious_banner",
    "other",
]
REASON_TAGS: tuple[str, ...] = get_args(ReasonTag)


def _max_words(limit: int):
    def check(text: str) -> str:
        words = text.split()
        if not words:
            raise ValueError("must not be empty")
        if len(words) > limit:
            raise ValueError(f"must be at most {limit} words (got {len(words)})")
        return text.strip()

    return check


class DecisionBase(BaseModel):
    """The decision every scenario shares. Each pack narrows `reason_tags` to its own tags."""

    model_config = ConfigDict(extra="forbid")

    glance_thought: str
    decision: Literal["add_to_cart", "leave"]  # add_to_cart = the scenario's conversion action
    items: list[str] = Field(default_factory=list)
    final_thought: str
    reason_tags: list[str] = Field(min_length=1, max_length=3)
    confidence: float = Field(ge=0, le=1)

    _glance = field_validator("glance_thought")(_max_words(14))
    _final = field_validator("final_thought")(_max_words(18))


@cache
def decision_model(tags: tuple[str, ...]) -> type[DecisionBase]:
    """The strict decision schema for one scenario: its reason tags are the only ones allowed."""
    tag = Literal.__getitem__(tags)  # type: ignore[attr-defined]
    return create_model(
        "CitizenDecision",
        __base__=DecisionBase,
        reason_tags=(list[tag], Field(min_length=1, max_length=3)),  # type: ignore[valid-type]
    )


CitizenDecision = decision_model(REASON_TAGS)  # Kulhad Corner's tags (the official scenario)


@dataclass(frozen=True)
class DecisionResult:
    decision: DecisionBase
    latency_ms: int
    usage: dict[str, Any] | None = None
    attempts: int = 1
    repairs: dict[str, int] | None = None  # {"json", "items", "budget"}: repair messages sent


class DecisionError(FlagTownError):
    code = "decision_failed"


class OverBudgetError(DecisionError):
    """The cart still costs more than the citizen has, after the one neutral repair (D-028)."""

    code = "over_budget"


class Decider(Protocol):
    model: str
    temperature: float | None
    prompt_version: str
    prompt_sha256: str | None

    async def decide(
        self, persona: Persona, page: RenderedPage, *, identifier: str
    ) -> DecisionResult: ...
