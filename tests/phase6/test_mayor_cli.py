"""Gate 6 · the Mayor CLI: approval needs the environment name typed (B15.4), Production
refusals exit non-zero, and `--dry-run` changes nothing."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from support.mayor import FakeCli, store_run
from typer.testing import CliRunner

from flagtown.cli import REFUSED_EXIT
from flagtown.cli import app as cli_app
from flagtown.mayor.results import FlagsmithResultIn, record_result
from flagtown.mayor.service import MayorService
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo


@pytest.fixture
def cli_env(settings, tmp_path: Path, monkeypatch) -> tuple[Repo, MayorService]:
    monkeypatch.setenv("FLAGTOWN_ENV_FILE", str(tmp_path / ".env"))
    repo = Repo(make_engine(settings.database_url))
    runs = RunManager(settings, repo=repo)
    mayor = MayorService(
        settings, repo, runs, None, cli=FakeCli(), env_key=lambda env: f"KEY{env.upper()}"
    )
    return repo, mayor


def make_brief(repo: Repo, mayor: MayorService, environment: str = "development"):
    run_id = store_run(
        repo, run_id=f"run_20261127-0000_{environment[:4]}_clit", environment=environment
    )
    if environment == "production":
        record_result(
            repo,
            run_id,
            FlagsmithResultIn(
                variants={
                    "a_la_carte": {"exposures": 100, "conversions": 40},
                    "combo_first": {"exposures": 100, "conversions": 60},
                },
                win_probability={"combo_first": 0.99},
            ),
        )
    return asyncio.run(mayor.brief(run_id, use_llm=False))


def invoke(*args: str, input: str | None = None):
    return CliRunner().invoke(cli_app, list(args), input=input)


def test_cli_approve_asks_for_the_environment_name(cli_env) -> None:
    repo, mayor = cli_env
    toggle = next(p for p in make_brief(repo, mayor).proposals if p.kind == "toggle_flag")
    result = invoke("mayor", "approve", toggle.id, "--by", "asha", input="development\n")
    assert result.exit_code == 0, result.output
    assert "Type the environment name" in result.output
    assert repo.get_proposal(toggle.id).status == "approved"


def test_cli_refuses_production_without_the_typed_name(cli_env) -> None:
    repo, mayor = cli_env
    winner = next(
        p for p in make_brief(repo, mayor, "production").proposals if p.kind == "set_winner_value"
    )
    for typed in ("\n", "prod\n", "Production\n"):
        result = invoke("mayor", "approve", winner.id, "--by", "asha", input=typed + "ended\n")
        assert result.exit_code == REFUSED_EXIT, result.output
        assert "Refused" in result.output
        assert repo.get_proposal(winner.id).status == "pending"
    not_ended = invoke("mayor", "approve", winner.id, "--by", "asha", input="production\nno\n")
    assert not_ended.exit_code == REFUSED_EXIT and "experiment" in not_ended.output.lower()
    ok = invoke("mayor", "approve", winner.id, "--by", "asha", input="production\nended\n")
    assert ok.exit_code == 0, ok.output
    assert repo.get_proposal(winner.id).status == "approved"
    refused = [r for r in repo.list_audit(proposal_id=winner.id) if r.outcome == "refused"]
    assert len(refused) == 4


def test_cli_dry_run_prints_the_exact_commands_and_changes_nothing(cli_env, monkeypatch) -> None:
    repo, mayor = cli_env
    followup = next(
        p for p in make_brief(repo, mayor).proposals if p.kind == "create_followup_flag"
    )
    calls = []
    monkeypatch.setattr("flagtown.mayor.executor.run_cli", lambda *a, **k: calls.append(a))
    result = invoke("mayor", "execute", followup.id, "--dry-run", "--by", "asha")
    assert result.exit_code == 0, result.output
    for command in mayor.repo.get_proposal(followup.id).commands_json and [
        c["display"] for c in __import__("json").loads(repo.get_proposal(followup.id).commands_json)
    ]:
        assert command in result.output.replace("\n", "") or command[:60] in result.output
    assert "nothing was changed" in result.output and calls == []
    assert repo.get_proposal(followup.id).status == "pending"


def test_cli_execute_refuses_an_unapproved_proposal(cli_env) -> None:
    repo, mayor = cli_env
    toggle = next(p for p in make_brief(repo, mayor).proposals if p.kind == "toggle_flag")
    result = invoke("mayor", "execute", toggle.id, "--by", "asha")
    assert result.exit_code == 1 and "approve it" in result.output
    assert repo.list_audit(proposal_id=toggle.id)[0].outcome == "refused"


def test_cli_reject(cli_env) -> None:
    repo, mayor = cli_env
    toggle = next(p for p in make_brief(repo, mayor).proposals if p.kind == "toggle_flag")
    assert (
        invoke("mayor", "reject", toggle.id, "--by", "ravi", "--reason", "not now").exit_code == 0
    )
    assert repo.get_proposal(toggle.id).status == "rejected"
    assert invoke("mayor", "reject", toggle.id, "--by", "ravi").exit_code == 1
