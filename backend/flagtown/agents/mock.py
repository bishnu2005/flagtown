"""The mock citizen (B11): deterministic rules for tests and offline development ONLY.

Its numbers mean nothing about real behaviour. That's why it refuses to exist outside
Development (A6): constructing it for production or calibration raises IntegrityError, and
the run manager refuses a mock run there too. Official results only ever come from the LLM
reading the rendered page.
"""

from __future__ import annotations

import asyncio
import hashlib

from flagtown.agents.citizen_schema import CitizenDecision, DecisionResult
from flagtown.core.errors import IntegrityError
from flagtown.core.scenario import RenderedPage
from flagtown.personas.schema import Persona


def _roll(identifier: str, salt: str = "mock") -> float:
    return int(hashlib.sha256(f"{salt}:{identifier}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


class MockDecider:
    model = "mock-v1"
    temperature: float | None = None
    prompt_version = "mock-rules-v1"
    prompt_sha256: str | None = None
    is_mock = True

    def __init__(self, environment: str, *, latency: tuple[float, float] = (0.05, 0.25)) -> None:
        if environment != "development":
            raise IntegrityError(
                f"The mock citizen is for tests and offline development only. It can never run "
                f"in {environment} (A6): official results must come from the LLM reading the page."
            )
        self.latency = latency

    async def decide(
        self, persona: Persona, page: RenderedPage, *, identifier: str
    ) -> DecisionResult:
        roll = _roll(identifier)
        low, high = self.latency
        delay = low + (high - low) * roll
        if delay > 0:
            await asyncio.sleep(delay)
        t = persona.traits
        featured = page.menu["sections"][0]["id"] == "featured"

        def make(decision, items, glance, final, tags) -> DecisionResult:
            return DecisionResult(
                CitizenDecision(
                    glance_thought=glance,
                    decision=decision,
                    items=items,
                    final_thought=final,
                    reason_tags=tags,
                    confidence=round(0.5 + 0.4 * roll, 2),
                ),
                latency_ms=int(delay * 1000),
            )

        if t.hunger_level == 1:
            return make(
                "leave",
                [],
                "A chai stall menu, but I'm not hungry.",
                "Not hungry right now, so I'll skip it.",
                ["not_hungry"],
            )
        if t.network == "2g" and t.time_pressure == "high":
            return make(
                "leave",
                [],
                "This page is crawling and I'm in a hurry.",
                "Too slow to load and I have no time.",
                ["slow_page", "no_time"],
            )
        if t.tea_preference == "prefers_coffee":
            if t.budget_inr >= 20:
                return make(
                    "add_to_cart",
                    ["filter_coffee"],
                    "Oh nice, they have filter coffee.",
                    "Filter coffee fits my budget, so I'll grab one.",
                    ["wants_coffee", "liked_item"],
                )
            return make(
                "leave",
                [],
                "Coffee is here but a bit pricey.",
                "I only want coffee and it's over my budget.",
                ["over_budget"],
            )
        if t.budget_inr < 15:
            return make(
                "leave",
                [],
                "Everything costs more than I have.",
                "Nothing fits my budget today, so I'm leaving.",
                ["over_budget"],
            )
        if featured and t.budget_inr >= 30:
            return make(
                "add_to_cart",
                ["combo_chai_samosa"],
                "Chai and samosa together for thirty, nice.",
                "One tap gets me chai and a samosa, an easy choice.",
                ["easy_choice", "good_value"],
            )
        if t.budget_inr >= 30 and roll < 0.5:
            return make(
                "add_to_cart",
                ["cutting_chai", "samosa"],
                "Cutting chai and a samosa sound good.",
                "Chai with a samosa fits my budget nicely.",
                ["fits_budget", "liked_item"],
            )
        if roll < 0.7:
            return make(
                "add_to_cart",
                ["cutting_chai"],
                "A quick cutting chai would be nice.",
                "A cutting chai is cheap and quick, so I'll take one.",
                ["fits_budget"],
            )
        return make(
            "leave",
            [],
            "So many options, I can't decide.",
            "Too many choices, I'll come back another time.",
            ["too_many_choices"],
        )


class GenericMockDecider:
    """Deterministic mock citizen for any scenario pack except Kulhad Corner (D-030).

    The rules use only the rendered page and the person's traits:
    - a person "just browsing" leaves 60% of the time;
    - a 2G connection under high time pressure leaves;
    - nothing affordable means leave (over_budget);
    - otherwise the person takes the first item they can afford, in page order.
    The tags come from the pack's own list. Like the Kulhad mock, it's for tests and offline
    development only, and refuses any environment but Development (A6).
    """

    model = "mock-generic-v1"
    temperature: float | None = None
    prompt_version = "mock-generic-rules-v1"
    prompt_sha256: str | None = None
    is_mock = True

    def __init__(
        self, environment: str, scenario, *, latency: tuple[float, float] = (0.05, 0.25)
    ) -> None:
        if environment != "development":
            raise IntegrityError(
                f"The mock citizen is for tests and offline development only. It can never run "
                f"in {environment} (A6): official results must come from the LLM reading the page."
            )
        self.scenario = scenario
        self.latency = latency

    def _tags(self, *wanted: str) -> list[str]:
        found = [t for t in wanted if t in self.scenario.reason_tags][:3]
        return found or ["other"]

    async def decide(
        self, persona: Persona, page: RenderedPage, *, identifier: str
    ) -> DecisionResult:
        roll = _roll(identifier)
        low, high = self.latency
        delay = low + (high - low) * roll
        if delay > 0:
            await asyncio.sleep(delay)
        t = persona.traits
        model = self.scenario.decision_model

        def make(decision: str, items: list[str], glance: str, final: str, tags: list[str]):
            return DecisionResult(
                model(
                    glance_thought=glance,
                    decision=decision,
                    items=items,
                    final_thought=final,
                    reason_tags=tags,
                    confidence=round(0.5 + 0.4 * roll, 2),
                ),
                latency_ms=int(delay * 1000),
            )

        shown = [item for section in page.menu["sections"] for item in section["items"]]
        affordable = [item for item in shown if item["price_inr"] <= t.budget_inr]
        if t.visit_intent == "just_browsing" and roll < 0.6:
            return make(
                "leave", [], "Just looking around for now.", "Nothing I need right now.",
                self._tags("not_needed", "other"),
            )  # fmt: skip
        if t.network == "2g" and t.time_pressure == "high":
            return make(
                "leave", [], "This page is crawling and I'm in a hurry.",
                "Too slow to load and I have no time.", self._tags("slow_page", "no_time"),
            )  # fmt: skip
        if not affordable:
            return make(
                "leave", [], "Everything costs more than I have.",
                "Nothing fits my budget today, so I'm leaving.", self._tags("over_budget"),
            )  # fmt: skip
        pick = affordable[0]
        featured = page.menu["sections"][0]["id"] == "featured" and pick is shown[0]
        tags = self._tags("easy_choice", "fits_budget") if featured else self._tags("fits_budget")
        return make(
            "add_to_cart", [pick["id"]], "Let me see what's here.",
            "The first thing I can afford looks fine, so I'll take it.", tags,
        )  # fmt: skip


def mock_decider_for(scenario, environment: str, *, latency: tuple[float, float] = (0.05, 0.25)):
    """The mock citizen for a scenario: Kulhad Corner's own rules, or the generic ones."""
    if getattr(getattr(scenario, "spec", None), "mock", "kulhad") == "kulhad":
        return MockDecider(environment, latency=latency)
    return GenericMockDecider(environment, scenario, latency=latency)
