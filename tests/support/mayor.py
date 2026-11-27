"""Helpers for the Mayor tests: a stored run with thoughts, facts built from it, a fake CLI."""

from __future__ import annotations

import copy
from typing import Any

from flagtown.flags.cli_runner import CliResult
from flagtown.mayor.analyze import build_facts
from flagtown.mayor.proposals import build_proposals
from flagtown.personas.generator import load_personas
from flagtown.sim.stats import Outcome
from flagtown.stall.scenario import KULHAD_CORNER
from flagtown.store.models import RunRow
from support.stats_fixture import FIXTURE

THOUGHTS = {
    "c0001": "Chai and samosa for ₹30 is all I need.",
    "c0002": "Everything costs more than I can spend today.",
    "c0003": "Masala chai sounds perfect right now.",
    "c0005": "The combo is one tap and easy.",
    "c0006": "Combo plus vada pav fills me up, even if the banner pushed it.",
    "c0007": "Too pushy, and I'm not hungry anyway.",
    "c0008": "Filter coffee is what I came for.",
}
RUN_ID = "run_20261127-1615_dev_fxtr"


def dev_outcomes() -> list[Outcome]:
    rows = []
    for outcome in copy.deepcopy(FIXTURE):
        if outcome.status == "decided":
            outcome.final_thought = THOUGHTS[outcome.citizen_id]
            outcome.glance_thought = "Let me see the menu."
            outcome.confidence = 0.8
        rows.append(outcome)
    return rows


def run_row(
    run_id: str = RUN_ID,
    environment: str = "development",
    mode: str = "live",
    status: str = "completed",
) -> RunRow:
    return RunRow(
        run_id=run_id,
        environment=environment,
        mode=mode,
        scenario="kulhad_corner",
        status=status,
        population_size=10,
        model="test-model",
        temperature=0.7,
        prompt_version="citizen-v1",
        prompt_sha256="a05394e17e49" + "0" * 52,
        persona_sha256="b" * 64,
        git_sha="test",
        created_at="2026-11-27T16:15:00.000000Z",
        started_at="2026-11-27T16:15:01.000000Z",
        ended_at="2026-11-27T16:17:55.000000Z",
    )


def dev_facts(result=None, environment: str = "development", world=None) -> dict[str, Any]:
    facts = build_facts(
        run_row(environment=environment),
        dev_outcomes(),
        load_personas(),
        KULHAD_CORNER,
        result=result,
        world=world,
    )
    facts["memo_id"] = "memo_20261127-1700_test"
    drafts = build_proposals(facts, env_key=lambda env: f"KEY{env.upper()}", project_id=56798)
    facts["proposals"] = [d.describe(f"prop_20261127-1700_te{i}a") for i, d in enumerate(drafts)]
    facts["mayor"] = {"duration_s": 1.2, "manual_baseline_min": 45}
    return facts


def store_run(
    repo,
    *,
    run_id: str = RUN_ID,
    environment: str = "development",
    mode: str = "live",
    status: str = "completed",
) -> str:
    repo.create_run(run_row(run_id, environment, mode, status))
    for outcome in dev_outcomes():
        repo.add_outcome(run_id, outcome)
    return run_id


class FakeCli:
    """Stands in for the Flagsmith CLI: records every call, fails when told to."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str], settings) -> CliResult:
        self.calls.append(list(args))
        command = "flagsmith " + " ".join(args)
        if self.fail:
            return CliResult(command, 1, "", "flagsmith: simulated failure")
        return CliResult(command, 0, "Updated.", "")


class FakeAdmin:
    """Stands in for AdminApi in executor tests."""

    instances: list[FakeAdmin] = []

    def __init__(self, settings=None, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[str, str, bool]] = []
        FakeAdmin.instances.append(self)

    def set_feature_enabled(self, env_key: str, feature: str, enabled: bool) -> str:
        self.calls.append((env_key, feature, enabled))
        if self.fail:
            raise RuntimeError("Admin API down")
        return f"POST /api/v1/environments/1/features/2/versions/ (enabled={str(enabled).lower()})"

    def close(self) -> None:
        pass
