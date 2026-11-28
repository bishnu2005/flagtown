"""Gate 7 · LIVE: the official Production run matches its pre-registration (Part C, B3).

`docs/EXPERIMENT.md` holds the frozen values in a ```json block. `docs/gates/phase-7-run.json`
names the official run once it has run. The checks:
- run.json's scenario, prompt, render fingerprint, model, temperature and personas equal the
  frozen values;
- the run's commit descends from the `preregistration` tag;
- local exposures = citizens processed − excluded, and they match the recording;
- the error rate is under 3%;
- every Flagsmith event was flushed;
- the festival banner was off and unchanged throughout.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from flagtown.config import load_settings
from flagtown.sim.replay import load_events
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo

pytestmark = pytest.mark.live
REPO_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = REPO_ROOT / "docs" / "EXPERIMENT.md"
OFFICIAL = REPO_ROOT / "docs" / "gates" / "phase-7-run.json"


def frozen() -> dict:
    match = re.search(r"```json frozen\n(.*?)\n```", EXPERIMENT.read_text(encoding="utf-8"), re.S)
    assert match, "docs/EXPERIMENT.md has no ```json frozen block"
    return json.loads(match.group(1))


def official() -> tuple[str, dict, list]:
    if not OFFICIAL.exists():
        pytest.fail("no official run recorded yet (docs/gates/phase-7-run.json)")
    run_id = json.loads(OFFICIAL.read_text())["run_id"]
    settings = load_settings()
    folder = Path(settings.runs_dir) / run_id
    meta = json.loads((folder / "run.json").read_text())
    outcomes = Repo(make_engine(settings.database_url)).outcomes(run_id)
    return run_id, meta, outcomes, load_events(folder / "events.jsonl")


def test_the_official_run_used_exactly_what_was_preregistered() -> None:
    values = frozen()
    run_id, meta, _, _ = official()
    assert meta["environment"] == "production" and meta["mode"] == "live", run_id
    assert meta["status"] == "completed", meta.get("error")
    assert meta["population_size"] == values["population"]
    for name in (
        "scenario",
        "scenario_sha256",
        "prompt_version",
        "prompt_sha256",
        "prompt_render_sha256",
        "model",
        "temperature",
        "persona_sha256",
    ):
        assert meta[name] == values[name], name
    for name in ("llm_provider", "llm_reasoning_effort"):  # the provider settings too (D-040)
        assert meta["config"].get(name) == values.get(name), name
    if "experiment_name" in values:  # the run entered the pre-registered experiment (D-040)
        assert (meta.get("flagsmith_experiment") or {}).get("name") == values["experiment_name"]
    tag_name = values.get("tag", "preregistration")  # each pre-registration has its own tag
    tag = subprocess.run(
        ["git", "rev-parse", f"{tag_name}^{{commit}}"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    assert tag.returncode == 0, f"the {tag_name} tag is missing"
    run_sha = meta["git_sha"].split()[0]
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", tag.stdout.strip(), run_sha], cwd=REPO_ROOT
    )
    assert ancestor.returncode == 0, "the run's commit doesn't descend from the preregistration"


def test_exposures_errors_flush_and_world() -> None:
    _, meta, outcomes, events = official()
    processed = len(outcomes)
    assert processed == meta["population_size"]
    excluded = sum(o.status == "excluded" for o in outcomes)
    exposures = sum(o.status in ("decided", "error") for o in outcomes)
    assert exposures == processed - excluded
    assert exposures == sum(e["type"] == "citizen.assigned" for e in events)
    errors = sum(o.status == "error" for o in outcomes)
    assert errors / processed < 0.03, f"{errors} errors of {processed}"
    conversions = [o for o in outcomes if o.converted]
    assert all(o.tracked for o in conversions)  # every add_to_cart reached Flagsmith
    assert meta["flushed"] is True
    world = meta["world"]
    assert world["changes"] == [], "the festival banner changed during the official run"
    assert world["initial"] and world["initial"]["festival_banner"]["enabled"] is False
