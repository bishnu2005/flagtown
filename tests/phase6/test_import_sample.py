"""Gate 6 (extra) · the committed sample can be loaded and briefed with no tokens or Flagsmith."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from support.mayor import FakeCli

from flagtown.mayor.memo import number_violations
from flagtown.mayor.service import MayorService
from flagtown.personas.generator import load_personas
from flagtown.sim.export import import_sample
from flagtown.sim.runner import RunManager
from flagtown.stall.scenario import KULHAD_CORNER
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "demo-run"


def test_import_rebuilds_every_decision_and_is_idempotent(settings) -> None:
    repo = Repo(make_engine(settings.database_url))
    meta = json.loads((SAMPLE / "run.json").read_text())
    run_id, imported = import_sample(
        SAMPLE, repo, Path(settings.runs_dir), load_personas(), KULHAD_CORNER
    )
    assert imported and run_id == meta["run_id"]
    outcomes = repo.outcomes(run_id)
    assert len(outcomes) == meta["totals"]["citizens"]
    assert sum(o.status == "decided" for o in outcomes) == meta["totals"]["decided"]
    assert sum(o.converted for o in outcomes) == meta["totals"]["conversions"]
    for o in outcomes:
        assert o.snapshot_text and o.variant in ("a_la_carte", "combo_first")
        assert o.identifier.startswith("ft-dev-") and o.identifier.endswith(o.citizen_id)
    assert (Path(settings.runs_dir) / run_id / "events.jsonl").exists()
    assert import_sample(SAMPLE, repo, Path(settings.runs_dir), load_personas(), KULHAD_CORNER) == (
        run_id,
        False,
    )


def test_the_imported_sample_can_be_briefed_offline(settings) -> None:
    repo = Repo(make_engine(settings.database_url))
    run_id, _ = import_sample(SAMPLE, repo, Path(settings.runs_dir), load_personas(), KULHAD_CORNER)
    runs = RunManager(settings, repo=repo)
    mayor = MayorService(settings, repo, runs, None, cli=FakeCli(), env_key=lambda e: "KEYDEV")
    brief = asyncio.run(mayor.brief(run_id, use_llm=False))
    facts = json.loads(brief.memo.facts_json)
    meta = json.loads((SAMPLE / "run.json").read_text())
    assert facts["local"]["totals"]["conversions"] == meta["totals"]["conversions"]
    assert number_violations(brief.memo.markdown, facts) == []
    assert brief.memo.source == "template"
