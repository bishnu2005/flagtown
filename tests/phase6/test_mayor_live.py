"""Gate 6 · LIVE: a Development toggle_flag proposal is approved and executed, the SDK reads the
change back, and the audit row says executed (B15, Part C).

The banner is turned off first, so the Mayor's proposal (turn it on) is a real change. Both
tests put it back off at the end. These are logged Development changes (D-021, D-026). The
memo for the H1 check is written to docs/gates/phase-6-memo.md, briefed on the committed live
sample run with the real LLM. The run data goes to a temp database.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import pytest
from support.mayor import FakeCli

from flagtown.config import load_settings
from flagtown.flags.admin import AdminApi
from flagtown.flags.cli_runner import cli_available, environment_client_key, set_flag_enabled
from flagtown.flags.sdk_gateway import environment_flag_states
from flagtown.mayor.executor import Executor
from flagtown.mayor.memo import number_violations
from flagtown.mayor.proposals import Command
from flagtown.mayor.service import MayorService
from flagtown.sim.export import import_sample
from flagtown.sim.runner import RunManager
from flagtown.sim.stats import compute_stats
from flagtown.store.db import make_engine
from flagtown.store.models import ProposalRow
from flagtown.store.repo import Repo

pytestmark = pytest.mark.live
REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE = REPO_ROOT / "samples" / "demo-run"
EVIDENCE = REPO_ROOT / "docs" / "gates" / "phase-6-memo.md"
READ_BACK_S = 20.0


def live_settings(tmp_path: Path):
    settings = load_settings()
    for needed in (
        "flagsmith_env_key_development",
        "flagsmith_admin_api_key",
        "flagsmith_project_id",
        "llm_api_key",
        "llm_model",
    ):
        if not getattr(settings, needed):
            pytest.fail(f"{needed.upper()} is not set: a required live check can't skip")
    if not cli_available():
        pytest.fail("the Flagsmith CLI is not installed (MT-12): a required live check can't skip")
    return settings.model_copy(
        update={"runs_dir": tmp_path / "runs", "database_url": f"sqlite:///{tmp_path / 'ft.db'}"}
    )


def banner_on(settings) -> bool:
    return bool(
        environment_flag_states("development", settings)[settings.flagsmith_festival_flag][0]
    )


def wait_for_banner(settings, expected: bool) -> float:
    started = time.monotonic()
    while time.monotonic() - started < READ_BACK_S:
        if banner_on(settings) is expected:
            return time.monotonic() - started
        time.sleep(1.5)
    raise AssertionError(f"the SDK never read the banner as {expected} within {READ_BACK_S:.0f} s")


def start_with_banner_off(settings) -> None:
    if banner_on(settings):
        result = set_flag_enabled(settings, "development", settings.flagsmith_festival_flag, False)
        assert result.ok, result.stderr
        wait_for_banner(settings, False)


def test_dev_toggle_flag_proposal_executes_and_reads_back(tmp_path: Path) -> None:
    settings = live_settings(tmp_path)
    start_with_banner_off(settings)
    repo = Repo(make_engine(settings.database_url))
    runs = RunManager(settings, repo=repo)
    run_id, _ = import_sample(SAMPLE, repo, Path(settings.runs_dir), runs.people, runs.scenario)
    mayor = MayorService(settings, repo, runs, runs.llm)  # real LLM, real CLI, real key lookup

    async def make_brief():
        try:
            return await mayor.brief(run_id, use_llm=True, actor="gate-6-live-test")
        finally:
            await runs.llm.aclose()

    try:
        brief = asyncio.run(make_brief())
        facts = json.loads(brief.memo.facts_json)
        assert number_violations(brief.memo.markdown, facts) == []
        stats = compute_stats(repo.outcomes(run_id), budgets=runs.budgets)
        rows = [
            f"| {v} | {b['exposures']} | {b['conversions']} | {b['conversion_rate']} |"
            for v, b in stats["variants"].items()
        ]
        EVIDENCE.write_text(
            "# Phase 6 · one generated memo, for the human check (H1)\n\n"
            f"Run `{run_id}` (the committed live sample) · narrative source **{brief.memo.source}** "
            f"(model `{brief.memo.model}`, attempts {facts['memo']['attempts']}).\n\n"
            "Cross-check against the stats endpoint (`GET /api/runs/{run_id}/stats`):\n\n"
            "| Variant | Exposures | Conversions | Rate |\n|---|---|---|---|\n"
            + "\n".join(rows)
            + "\n\n---\n\n"
            + brief.memo.markdown,
            encoding="utf-8",
        )
        toggle = next(p for p in brief.proposals if p.kind == "toggle_flag")
        assert json.loads(toggle.commands_json)[0]["argv"][4] == "--enable"
        mayor.approve(toggle.id, approver="gate-6-live-test", confirm_environment="development")
        report = mayor.execute(toggle.id, actor="gate-6-live-test")
        assert report.status == "executed", report.to_json()
        assert report.attempts[0].via == "flagsmith-cli"
        seconds = wait_for_banner(settings, True)  # the SDK sees the change
        audit = repo.list_audit(proposal_id=toggle.id)
        assert audit[0].action == "execute" and audit[0].outcome == "executed"
        assert repo.get_proposal(toggle.id).status == "executed"
        print(f"\nCLI toggle read back by the SDK after {seconds:.1f} s; memo {brief.memo.source}")
    finally:
        set_flag_enabled(settings, "development", settings.flagsmith_festival_flag, False)
        wait_for_banner(settings, False)


def test_admin_api_fallback_toggles_development_for_real(tmp_path: Path) -> None:
    settings = live_settings(tmp_path)
    start_with_banner_off(settings)
    repo = Repo(make_engine(settings.database_url))
    flag = settings.flagsmith_festival_flag
    command = Command(
        ["flagsmith", "flag", "update", flag, "--enable", "--yes"],
        fallback={
            "action": "set_enabled",
            "environment": "development",
            "feature": flag,
            "enabled": True,
        },
    )
    row = repo.add_proposal(
        ProposalRow(
            id="prop_live_fallback",
            kind="toggle_flag",
            title="fallback check",
            rationale="Gate 6 live: the Admin API fallback",
            environment="development",
            risk="low",
            reversible=True,
            commands_json=json.dumps([command.to_json()]),
            status="approved",
            created_at="2026-11-27T00:00:00.000000Z",
        )
    )
    executor = Executor(
        settings,
        repo,
        cli=FakeCli(fail=True),  # force the fallback
        env_key=lambda env: environment_client_key(settings, env),
    )
    try:
        report = executor.run(row, actor="gate-6-live-test", dry_run=False)
        assert report.status == "executed", report.to_json()
        assert [(a.via, a.outcome) for a in report.attempts] == [
            ("flagsmith-cli", "error"),
            ("admin-api", "ok"),
        ]
        assert report.attempts[1].command.startswith("POST /api/v1/environments/")
        seconds = wait_for_banner(settings, True)
        print(f"\nAdmin API fallback read back by the SDK after {seconds:.1f} s")
    finally:
        api = AdminApi(settings)
        try:
            api.set_feature_enabled(environment_client_key(settings, "development"), flag, False)
        finally:
            api.close()
        wait_for_banner(settings, False)
