"""Runs API (B13): start, list, inspect and stop simulation runs.

Phase 3 ships these four endpoints. Phase 5 adds stats, decisions and the rest of the contract.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from flagtown.sim.runner import Run, RunManager, RunNotFound
from flagtown.store.models import RunRow

router = APIRouter(prefix="/api/runs", tags=["runs"])


class StartRunRequest(BaseModel):
    environment: Literal["development", "production", "calibration"]
    population_size: int = Field(ge=1, le=400)
    mode: Literal["live", "mock"]


class StartRunResponse(BaseModel):
    run_id: str
    status: str


class RunSummary(BaseModel):
    run_id: str
    environment: str
    mode: str
    status: str
    population_size: int
    model: str | None
    prompt_version: str | None
    created_at: str
    started_at: str | None
    ended_at: str | None
    counts: dict[str, Any]


def _from_run(run: Run) -> RunSummary:
    return RunSummary(**{k: v for k, v in run.info().items()}, counts=run.stats()["totals"])


def _from_row(row: RunRow) -> RunSummary:
    return RunSummary(
        run_id=row.run_id,
        environment=row.environment,
        mode=row.mode,
        status=row.status,
        population_size=row.population_size,
        model=row.model,
        prompt_version=row.prompt_version,
        created_at=row.created_at,
        started_at=row.started_at,
        ended_at=row.ended_at,
        counts=json.loads(row.totals_json or "{}"),
    )


def summary(manager: RunManager, run_id: str) -> RunSummary:
    run = manager.get(run_id)
    if run is not None:
        return _from_run(run)
    row = manager.repo.get_run(run_id)
    if row is None:
        raise RunNotFound(f"No run {run_id}.")
    return _from_row(row)


@router.post("", status_code=201, response_model=StartRunResponse, summary="Start a run")
async def start_run(body: StartRunRequest, request: Request) -> StartRunResponse:
    manager: RunManager = request.app.state.runs
    run = await manager.start(body.environment, body.population_size, body.mode)
    return StartRunResponse(run_id=run.run_id, status=run.status)


@router.get("", response_model=list[RunSummary], summary="List runs, newest first")
async def list_runs(request: Request) -> list[RunSummary]:
    manager: RunManager = request.app.state.runs
    return [summary(manager, row.run_id) for row in manager.repo.list_runs()]


@router.get("/{run_id}", response_model=RunSummary, summary="One run: status and counts")
async def get_run(run_id: str, request: Request) -> RunSummary:
    return summary(request.app.state.runs, run_id)


@router.post(
    "/{run_id}/stop",
    status_code=202,
    response_model=StartRunResponse,
    summary="Stop gracefully: citizens already in flight finish",
)
async def stop_run(run_id: str, request: Request) -> StartRunResponse:
    run = await request.app.state.runs.stop(run_id)
    return StartRunResponse(run_id=run.run_id, status=run.status)
