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
from flagtown.sim.realism import decisions_markdown, realism_markdown, realism_report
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

    async def get_experiment_flag(self, identifier, traits, **scenario):
        return await self.inner.get_experiment_flag(identifier, traits, **scenario)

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

    report = realism_report(outcomes, manager.people)
    assert "a_la_carte" not in str(report) and "combo_first" not in str(report)
    lines = [
        "# Phase 4 · 10 live decisions for the human check (H1)",
        "",
        f"Run `{run.run_id}` · model `{run.decider.model}` · prompt `{run.decider.prompt_version}` "
        f"(sha256 `{run.decider.prompt_sha256[:12]}…`, render `{manager.prompt_render_sha256[:12]}…`)"
        f" · personas `{manager.people[0].traits.persona_version}`",
        "",
        "Variant-blind (D-028): this is a tuning run, so no menu or per-menu result is shown. "
        "The point is whether each citizen reads as in character and sensible.",
        "",
        *realism_markdown(report),
        "",
        *decisions_markdown(outcomes, manager.people, limit=10, blind=True),
    ]
    EVIDENCE.write_text("\n".join(lines) + "\n")
