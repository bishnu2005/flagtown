"""Committed recordings (B6 `samples/`): list them, and load one into the database.

Each one is a real run, recorded live and committed, so anyone can replay it without keys. The
WebSocket replays a sample by its run id (D-025). Importing one rebuilds its decisions in the
database, so the decision details and the Mayor work on it too (D-026). Importing twice is
harmless: the second call finds the run and changes nothing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from flagtown.api.runs import RunSummary, summary
from flagtown.core.errors import FlagTownError
from flagtown.scenarios import available, get_scenario
from flagtown.sim.export import import_sample
from flagtown.sim.names import sample_names
from flagtown.sim.replay import committed_samples

router = APIRouter(prefix="/api/samples", tags=["samples"])


class SampleOut(BaseModel):
    run_id: str
    label: str = Field(description='A name for people, e.g. "Recording: demo run"')
    folder: str
    scenario: str
    environment: str
    mode: str
    status: str
    population_size: int
    model: str | None
    prompt_version: str | None
    started_at: str | None
    ended_at: str | None
    totals: dict[str, int]
    events: int


def _scenario_key(meta: dict[str, Any], default: str) -> str:
    key = meta.get("scenario") or default
    if key not in available():
        raise FlagTownError(
            f"Sample {meta['run_id']} uses scenario {key!r}, which isn't installed here.",
            code="unknown_scenario",
            status_code=422,
        )
    return key


@router.get("", response_model=list[SampleOut], summary="Committed real recordings to replay")
def list_samples(request: Request) -> list[SampleOut]:
    default = request.app.state.runs.scenario.key
    labels = sample_names()
    out = []
    for folder, meta in committed_samples():
        lines = (folder / "events.jsonl").read_text(encoding="utf-8").splitlines()
        out.append(
            SampleOut(
                run_id=meta["run_id"],
                label=labels[meta["run_id"]],
                folder=folder.name,
                scenario=meta.get("scenario") or default,
                environment=meta["environment"],
                mode=meta["mode"],
                status=meta["status"],
                population_size=meta["population_size"],
                model=meta.get("model"),
                prompt_version=meta.get("prompt_version"),
                started_at=meta.get("started_at"),
                ended_at=meta.get("ended_at"),
                totals=meta.get("totals") or {},
                events=sum(1 for line in lines if line.strip()),
            )
        )
    return out


@router.post(
    "/{run_id}/import",
    response_model=RunSummary,
    summary="Load a committed recording into the database (decision details, the Mayor)",
)
def import_committed_sample(run_id: str, request: Request) -> RunSummary:
    manager = request.app.state.runs
    match = next(((f, m) for f, m in committed_samples() if m.get("run_id") == run_id), None)
    if match is None:
        raise FlagTownError(
            f"No committed sample {run_id}.", code="sample_not_found", status_code=404
        )
    folder, meta = match
    pack = get_scenario(_scenario_key(meta, manager.scenario.key))
    import_sample(folder, manager.repo, Path(manager.settings.runs_dir), manager.people, pack)
    return summary(manager, run_id)
