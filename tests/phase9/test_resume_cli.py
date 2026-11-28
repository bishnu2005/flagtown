"""`flagtown resume` (D-038): a paused run continues under its own id, retrying only the citizens
the pause cut off. The official run needs this: a budget pause leaves it `paused`, and Gate 7
requires `completed`.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from typer.testing import CliRunner

from flagtown.cli import app
from flagtown.config import ENV_FILE_VAR
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo


def test_resume_finishes_a_paused_run_and_retries_only_the_cut_off_citizens(
    settings, clean_env, tmp_path: Path
) -> None:
    clean_env.setenv(ENV_FILE_VAR, str(tmp_path / ".env"))
    repo = Repo(make_engine(settings.database_url))
    manager = RunManager(settings, repo=repo)

    async def first():
        run = await manager.start("development", 6, "mock")
        await manager.wait(run.run_id)
        await manager.shutdown()
        return run.run_id

    run_id = asyncio.run(first())
    outcomes = repo.outcomes(run_id)
    kept = {o.citizen_id: o.final_thought for o in outcomes[2:]}
    for cut in outcomes[:2]:  # what a budget pause leaves behind
        cut.status, cut.error_stage, cut.decision = "error", "budget", None
        repo.add_outcome(run_id, cut)
    repo.update_run(run_id, status="paused")

    result = CliRunner().invoke(app, ["resume", "test run 1", "--no-blind"])
    assert result.exit_code == 0, result.output
    assert "status completed" in result.output and "mayor brief" in result.output

    after = repo.outcomes(run_id)
    assert len(after) == 6 and all(o.status == "decided" for o in after)
    assert {o.citizen_id: o.final_thought for o in after if o.citizen_id in kept} == kept
    assert repo.get_run(run_id).status == "completed"


def test_resume_refuses_a_run_that_is_not_paused(settings, clean_env, tmp_path: Path) -> None:
    clean_env.setenv(ENV_FILE_VAR, str(tmp_path / ".env"))
    manager = RunManager(settings, repo=Repo(make_engine(settings.database_url)))

    async def first():
        run = await manager.start("development", 3, "mock")
        await manager.wait(run.run_id)
        await manager.shutdown()

    asyncio.run(first())
    result = CliRunner().invoke(app, ["resume", "test run 1"])
    assert result.exit_code == 1
    assert "only paused or stopped runs" in " ".join(result.output.split())


def test_a_completed_run_with_citizens_the_ai_never_answered_can_resume(
    settings, clean_env, tmp_path: Path
) -> None:
    """D-043: Gemini's daily quota refused the last citizens of a run that then ended
    "completed". Only those citizens are retried; the answered ones are kept."""
    clean_env.setenv(ENV_FILE_VAR, str(tmp_path / ".env"))
    repo = Repo(make_engine(settings.database_url))
    manager = RunManager(settings, repo=repo)

    async def first():
        run = await manager.start("development", 5, "mock")
        await manager.wait(run.run_id)
        await manager.shutdown()
        return run.run_id

    run_id = asyncio.run(first())
    outcomes = repo.outcomes(run_id)
    refused = outcomes[-1]
    refused.status, refused.error_stage, refused.decision = "error", "decide", None
    refused.error_message = "LLM unavailable after 4 attempts: 429: quota exceeded"
    repo.add_outcome(run_id, refused)
    assert repo.get_run(run_id).status == "completed"

    result = CliRunner().invoke(app, ["resume", "test run 1", "--no-blind"])
    assert result.exit_code == 0, result.output
    after = repo.outcomes(run_id)
    assert len(after) == 5 and all(o.status == "decided" for o in after)
