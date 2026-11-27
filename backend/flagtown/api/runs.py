"""Runs API (B13): start, list, inspect and stop runs; their stats (local mirror), decisions,
and the official Flagsmith result.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from flagtown.api.citizens import check_segment
from flagtown.core.clock import iso_now
from flagtown.core.errors import FlagTownError
from flagtown.experiment import VARIANTS
from flagtown.sim.runner import Run, RunManager, RunNotFound
from flagtown.sim.stats import Outcome, compute_stats
from flagtown.store.models import FlagsmithResultRow, RunRow

VARIANT_VALUES = tuple(v.value for v in VARIANTS)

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


# ---------------------------------------------------------------------- stats


class VariantStats(BaseModel):
    exposures: int
    conversions: int
    conversion_rate: float | None
    avg_cart_value_inr: float | None
    errors: int
    excluded: int


class StatsTotals(BaseModel):
    citizens: int
    assigned: int
    decided: int
    conversions: int
    errors: int
    excluded: int
    untracked_conversions: int


class ReasonCount(BaseModel):
    tag: str
    count: int


class Guardrail(BaseModel):
    felt_pushy_rate: dict[str, float | None]


class Quality(BaseModel):
    over_budget_carts: dict[str, int | None]


class FlagsmithResultOut(BaseModel):
    id: int
    run_id: str
    experiment_id: int | None
    source: Literal["flagsmith_api", "entered_from_dashboard"]
    recorded_at: str
    result: dict[str, Any]


class RunStatsResponse(BaseModel):
    run_id: str
    label: Literal["local mirror"]
    segment: str
    totals: StatsTotals
    variants: dict[str, VariantStats]
    segments: dict[str, dict[str, VariantStats]]
    top_reasons: dict[str, list[ReasonCount]]
    guardrail: Guardrail
    quality: Quality
    flagsmith_result: FlagsmithResultOut | None


def _require_run(manager: RunManager, run_id: str) -> None:
    if manager.get(run_id) is None and manager.repo.get_run(run_id) is None:
        raise RunNotFound(f"No run {run_id}.")


def _result_out(row: FlagsmithResultRow | None) -> FlagsmithResultOut | None:
    if row is None or row.id is None:
        return None
    return FlagsmithResultOut(
        id=row.id,
        run_id=row.run_id,
        experiment_id=row.experiment_id,
        source=row.source,  # type: ignore[arg-type]
        recorded_at=row.recorded_at,
        result=json.loads(row.payload_json),
    )


@router.get(
    "/{run_id}/stats",
    response_model=RunStatsResponse,
    summary="Local-mirror stats (B14), plus the official Flagsmith result once recorded",
)
async def run_stats(
    run_id: str,
    request: Request,
    segment: str | None = Query(
        None, description="all, budget_students, slow_network or hindi_readers"
    ),
) -> RunStatsResponse:
    manager: RunManager = request.app.state.runs
    _require_run(manager, run_id)
    stats = compute_stats(
        manager.repo.outcomes(run_id),
        segment=check_segment(segment),
        variants=manager.scenario.variants,
        budgets=manager.budgets,
    )
    return RunStatsResponse(
        run_id=run_id,
        **stats,
        flagsmith_result=_result_out(manager.repo.latest_flagsmith_result(run_id)),
    )


# ---------------------------------------------------------------------- decisions


class DecisionSummary(BaseModel):
    citizen_id: str
    identifier: str
    status: Literal["decided", "excluded", "error"]
    segments: list[str]
    variant: str | None
    variant_key: str | None
    language: str | None
    banner_text: str | None
    decision: Literal["add_to_cart", "leave"] | None
    items: list[str]
    cart_value_inr: int
    glance_thought: str | None
    final_thought: str | None
    reason_tags: list[str]
    confidence: float | None
    latency_ms: int | None
    tracked: bool
    excluded_reason: str | None
    error_stage: str | None
    created_at: str | None


class DecisionPage(BaseModel):
    run_id: str
    total: int
    limit: int
    offset: int
    decisions: list[DecisionSummary]


class DecisionDetail(DecisionSummary):
    run_id: str
    error_message: str | None
    snapshot_text: str | None
    snapshot_sha256: str | None
    menu: dict[str, Any] | None
    model: str | None
    temperature: float | None
    prompt_version: str | None
    prompt_sha256: str | None
    usage: dict[str, Any] | None


def _summary_fields(outcome: Outcome) -> dict[str, Any]:
    return {name: getattr(outcome, name) for name in DecisionSummary.model_fields}


@router.get(
    "/{run_id}/decisions",
    response_model=DecisionPage,
    summary="The run's decisions, filtered (summaries: the detail has the snapshot)",
)
async def run_decisions(
    run_id: str,
    request: Request,
    variant: str | None = Query(None),
    decision: str | None = Query(None, description="add_to_cart or leave"),
    segment: str | None = Query(None),
    limit: int = Query(100, ge=1, le=400),
    offset: int = Query(0, ge=0),
) -> DecisionPage:
    manager: RunManager = request.app.state.runs
    _require_run(manager, run_id)
    if variant is not None and variant not in manager.scenario.variants:
        raise FlagTownError(
            f"unknown variant {variant!r}; use one of: {', '.join(manager.scenario.variants)}",
            code="bad_request",
            status_code=400,
        )
    if decision is not None and decision not in ("add_to_cart", "leave"):
        raise FlagTownError(
            "decision must be add_to_cart or leave", code="bad_request", status_code=400
        )
    wanted = check_segment(segment)
    rows = [
        o
        for o in manager.repo.outcomes(run_id)
        if (variant is None or o.variant == variant)
        and (decision is None or (o.status == "decided" and o.decision == decision))
        and (wanted is None or wanted in o.segments)
    ]
    return DecisionPage(
        run_id=run_id,
        total=len(rows),
        limit=limit,
        offset=offset,
        decisions=[DecisionSummary(**_summary_fields(o)) for o in rows[offset : offset + limit]],
    )


@router.get(
    "/{run_id}/decisions/{citizen_id}",
    response_model=DecisionDetail,
    summary="One decision in full: snapshot text, the menu as rendered, model and prompt",
)
async def run_decision(run_id: str, citizen_id: str, request: Request) -> DecisionDetail:
    manager: RunManager = request.app.state.runs
    _require_run(manager, run_id)
    outcome = manager.repo.outcome(run_id, citizen_id)
    if outcome is None:
        raise FlagTownError(
            f"{citizen_id} has no decision in {run_id}.",
            code="decision_not_found",
            status_code=404,
        )
    menu = None
    person = next((p for p in manager.people if p.citizen_id == citizen_id), None)
    if outcome.variant is not None and person is not None:
        menu = manager.scenario.render(
            outcome.variant,
            language=outcome.language or "en",
            banner_text=outcome.banner_text,
            network=person.traits.network,
        ).menu
    return DecisionDetail(
        **_summary_fields(outcome),
        run_id=run_id,
        error_message=outcome.error_message,
        snapshot_text=outcome.snapshot_text,
        snapshot_sha256=outcome.snapshot_sha256,
        menu=menu,
        model=outcome.model,
        temperature=outcome.temperature,
        prompt_version=outcome.prompt_version,
        prompt_sha256=outcome.prompt_sha256,
        usage=outcome.usage,
    )


# ---------------------------------------------------------------------- the official result


class VariantResultIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exposures: int = Field(ge=0)
    conversions: int = Field(ge=0)
    conversion_rate: float | None = Field(None, ge=0, le=1)
    credible_interval: tuple[float, float] | None = Field(
        None, description="[low, high] of the conversion rate, each 0–1"
    )

    @model_validator(mode="after")
    def _consistent(self) -> VariantResultIn:
        if self.conversions > self.exposures:
            raise ValueError("conversions can't exceed exposures")
        if self.credible_interval is not None:
            low, high = self.credible_interval
            if not 0 <= low <= high <= 1:
                raise ValueError("credible_interval must be [low, high] with 0 ≤ low ≤ high ≤ 1")
        return self


class FlagsmithResultIn(BaseModel):
    """The official result: typed in from the dashboard, or fetched from Flagsmith's API."""

    model_config = ConfigDict(extra="forbid")

    source: Literal["entered_from_dashboard", "flagsmith_api"] = "entered_from_dashboard"
    experiment_id: int | None = None
    variants: dict[str, VariantResultIn] = Field(min_length=1)
    win_probability: dict[str, float] | None = None
    winner: str | None = None
    entered_by: str | None = Field(None, max_length=80)
    notes: str | None = Field(None, max_length=2000)
    raw: dict[str, Any] | None = Field(None, description="Flagsmith's own payload, when fetched")

    @model_validator(mode="after")
    def _known_variants(self) -> FlagsmithResultIn:
        unknown = set(self.variants) - set(VARIANT_VALUES)
        if unknown:
            raise ValueError(f"unknown variants {sorted(unknown)}; use {list(VARIANT_VALUES)}")
        for name, p in (self.win_probability or {}).items():
            if name not in VARIANT_VALUES:
                raise ValueError(f"win_probability names an unknown variant {name!r}")
            if not 0 <= p <= 1:
                raise ValueError("win_probability values must be between 0 and 1")
        if self.winner is not None and self.winner not in VARIANT_VALUES:
            raise ValueError(f"winner must be one of {list(VARIANT_VALUES)}")
        return self


@router.post(
    "/{run_id}/flagsmith-result",
    status_code=201,
    response_model=FlagsmithResultOut,
    summary="Record the official Flagsmith result for this run",
)
async def record_flagsmith_result(
    run_id: str, body: FlagsmithResultIn, request: Request
) -> FlagsmithResultOut:
    manager: RunManager = request.app.state.runs
    _require_run(manager, run_id)
    row = manager.repo.add_flagsmith_result(
        FlagsmithResultRow(
            run_id=run_id,
            experiment_id=body.experiment_id,
            source=body.source,
            payload_json=json.dumps(body.model_dump(mode="json"), ensure_ascii=False),
            recorded_at=iso_now(),
        )
    )
    result = _result_out(row)
    assert result is not None
    return result
