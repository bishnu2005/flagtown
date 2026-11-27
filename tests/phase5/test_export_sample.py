"""Gate 5 · `flagtown export-sample` copies a finished recording into samples/, checked first."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from flagtown.cli import app as cli_app
from flagtown.core.errors import FlagTownError
from flagtown.sim.export import export_sample
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo


def recorded(settings, size: int = 5) -> Path:
    manager = RunManager(
        settings, repo=Repo(make_engine(settings.database_url)), mock_latency=(0.0, 0.01)
    )

    async def main():
        run = await manager.start("development", size, "mock")
        await manager.wait(run.run_id)
        return run

    run = asyncio.run(main())
    return Path(settings.runs_dir) / run.run_id


def test_export_copies_and_validates(settings, tmp_path: Path) -> None:
    source = recorded(settings)
    dest = tmp_path / "sample"
    result = export_sample(source, dest)
    assert result.events == len((source / "events.jsonl").read_text().splitlines())
    for name in ("events.jsonl", "run.json"):
        assert (dest / name).read_bytes() == (source / name).read_bytes()
    readme = (dest / "README.md").read_text()
    assert source.name in readme and "replay=true" in readme


def test_export_refuses_overwrite_without_force(settings, tmp_path: Path) -> None:
    source = recorded(settings)
    dest = tmp_path / "sample"
    export_sample(source, dest)
    with pytest.raises(FlagTownError, match="already") as excinfo:
        export_sample(source, dest)
    assert excinfo.value.code == "sample_exists"
    export_sample(source, dest, force=True)


def test_export_refuses_unfinished_or_broken_runs(settings, tmp_path: Path) -> None:
    source = recorded(settings)
    meta = json.loads((source / "run.json").read_text())
    (source / "run.json").write_text(json.dumps({**meta, "status": "running"}))
    with pytest.raises(FlagTownError, match="running"):
        export_sample(source, tmp_path / "a")
    (source / "run.json").write_text(json.dumps(meta))
    with (source / "events.jsonl").open("a") as handle:
        handle.write("{not json\n")
    with pytest.raises(FlagTownError, match="line"):
        export_sample(source, tmp_path / "b")
    with pytest.raises(FlagTownError, match="No recording"):
        export_sample(tmp_path / "missing", tmp_path / "c")


def test_cli_export_sample(settings, tmp_path: Path, monkeypatch) -> None:
    source = recorded(settings)
    monkeypatch.setenv("FLAGTOWN_ENV_FILE", str(tmp_path / ".env"))
    dest = tmp_path / "cli-sample"
    result = CliRunner().invoke(cli_app, ["export-sample", source.name, "--to", str(dest)])
    assert result.exit_code == 0, result.output
    assert (dest / "events.jsonl").exists() and source.name in result.output
