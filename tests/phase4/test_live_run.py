"""Gate 4 · LIVE: a 20-citizen run in Development against real Flagsmith and the real LLM.

Pass criteria (Part C): error rate < 5%; both variants assigned; 100% of decisions
schema-valid; track_event calls = add_to_cart decisions; events flushed with no SDK warning.
Ten decisions are written to docs/gates/phase-4-decisions.md for the human check (H1).
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import pytest

from flagtown.agents.citizen import CitizenDecision
from flagtown.config import load_settings
from flagtown.flags.gateway import GatewayRegistry
from flagtown.flags.sdk_gateway import SdkGateway
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo

pytestmark = pytest.mark.live

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = REPO_ROOT / "docs" / "gates" / "phase-4-decisions.md"


class CountingGateway:
    """Wraps the real SdkGateway and counts what the engine asks it to do."""

    def __init__(self, inner: SdkGateway) -> None:
        self.inner = inner
        self.environment = inner.environment
        self.tracked: list[tuple[str, float | None]] = []
        self.flushes = 0

    async def get_identity_flags(self, identifier, traits):
        return await self.inner.get_identity_flags(identifier, traits)

    async def get_experiment_flag(self, identifier, traits):
        return await self.inner.get_experiment_flag(identifier, traits)

    async def track_event(self, identifier, event, value=None):
        self.tracked.append((identifier, value))
        await self.inner.track_event(identifier, event, value)

    async def get_environment_flags(self):
        return await self.inner.get_environment_flags()

    async def flush(self):
        self.flushes += 1
        await self.inner.flush()

    async def close(self):
        await self.inner.close()


def test_20_citizen_live_development_run(caplog: pytest.LogCaptureFixture) -> None:
    settings = load_settings()
    for needed in ("flagsmith_env_key_development", "llm_api_key", "llm_model"):
        if not getattr(settings, needed):
            pytest.fail(f"{needed.upper()} is not set: a required live check can't skip")
    wrappers: dict[str, CountingGateway] = {}

    def factory(env, s):
        wrappers[env] = CountingGateway(SdkGateway(env, s))
        return wrappers[env]

    registry = GatewayRegistry(settings, factory=factory)
    manager = RunManager(settings, repo=Repo(make_engine(settings.database_url)), gateways=registry)

    async def main():
        try:
            run = await manager.start("development", 20, "live")
            await manager.wait(run.run_id)
            return run
        finally:
            await registry.close_all()

    with caplog.at_level(logging.WARNING, logger="flagsmith"):
        run = asyncio.run(main())

    outcomes = run.outcomes
    assert run.status == "completed", run.error
    assert len(outcomes) == 20
    errors = [o for o in outcomes if o.status == "error"]
    assert len(errors) / 20 < 0.05, [(o.citizen_id, o.error_stage, o.error_message) for o in errors]
    assert {o.variant for o in outcomes if o.status != "excluded"} == {"a_la_carte", "combo_first"}
    decided = [o for o in outcomes if o.status == "decided"]
    for o in decided:
        CitizenDecision.model_validate(
            {
                "glance_thought": o.glance_thought,
                "decision": o.decision,
                "items": o.items,
                "final_thought": o.final_thought,
                "reason_tags": o.reason_tags,
                "confidence": o.confidence,
            }
        )
    gateway = wrappers["development"]
    conversions = [o for o in decided if o.decision == "add_to_cart"]
    assert len(gateway.tracked) == len(conversions)
    assert sorted(v for _, v in gateway.tracked) == sorted(o.cart_value_inr for o in conversions)
    assert gateway.flushes >= 1
    problems = [
        r.getMessage()
        for r in caplog.records
        if r.name.startswith("flagsmith") and r.levelno >= logging.WARNING
    ]
    assert not problems, problems

    people = {p.citizen_id: p for p in manager.people}
    over_budget = [  # measured, never corrected (D-024)
        o for o in conversions if (o.cart_value_inr or 0) > people[o.citizen_id].traits.budget_inr
    ]
    by_variant = {
        v: [o for o in decided if o.variant == v] for v in sorted({o.variant for o in decided})
    }
    lines = [
        "# Phase 4 · 10 live decisions for the human check (H1)",
        "",
        f"Run `{run.run_id}` · model `{run.decider.model}` · prompt `{run.decider.prompt_version}` "
        f"(sha256 `{run.decider.prompt_sha256[:12]}…`, render `{manager.prompt_render_sha256[:12]}…`)",
        "",
        f"All {len(outcomes)} citizens: {len(decided)} decided, {len(errors)} errors, "
        f"{len(conversions)} add_to_cart (= {len(gateway.tracked)} `track_event` calls). "
        + " · ".join(
            f"{v}: {sum(o.decision == 'add_to_cart' for o in rows)}/{len(rows)} added"
            for v, rows in by_variant.items()
        )
        + f" · carts over the citizen's budget: {len(over_budget)} of {len(conversions)}.",
        "",
        "These are 20 citizens: too few to compare the menus. The point here is whether each "
        "decision reads as in character and sensible.",
        "",
    ]
    for o in decided[:10]:
        t = people[o.citizen_id].traits
        flag = " ⚠️ over budget" if o in over_budget else ""
        lines += [
            f"## {o.citizen_id} · {people[o.citizen_id].name} · {t.age}, {t.occupation}, "
            f"₹{t.budget_inr}, {t.network}, {t.preferred_language}, {t.tea_preference}, "
            f"hunger {t.hunger_level}/5, {t.time_pressure} time pressure",
            f"- Saw: **{o.variant}** ({o.language})",
            f"- Glance: “{o.glance_thought}”",
            f"- Decision: **{o.decision}** {o.items} → ₹{o.cart_value_inr}{flag}",
            f"- Why: “{o.final_thought}” · tags {o.reason_tags} · confidence {o.confidence}",
            "",
        ]
    EVIDENCE.write_text("\n".join(lines) + "\n")
