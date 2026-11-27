"""Citizens API (B13): the 400 personas with their computed segments, and each one's history."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel

from flagtown.core.errors import FlagTownError
from flagtown.personas.schema import Persona, Traits
from flagtown.sim.segments import SEGMENTS, segments_for

router = APIRouter(prefix="/api/citizens", tags=["citizens"])


class CitizenOut(BaseModel):
    citizen_id: str
    name: str
    avatar_seed: int
    home_tile: tuple[int, int]
    traits: Traits
    segments: list[str]


class CitizenPage(BaseModel):
    total: int
    limit: int
    offset: int
    segment: str | None
    citizens: list[CitizenOut]


class CitizenDecisionOut(BaseModel):
    run_id: str
    environment: str
    mode: str
    run_status: str
    status: str
    variant: str | None
    decision: str | None
    items: list[str]
    cart_value_inr: int
    final_thought: str | None
    reason_tags: list[str]
    created_at: str | None


class CitizenDetail(CitizenOut):
    decisions: list[CitizenDecisionOut]


def citizen_out(person: Persona) -> CitizenOut:
    return CitizenOut(
        citizen_id=person.citizen_id,
        name=person.name,
        avatar_seed=person.avatar_seed,
        home_tile=person.home_tile,
        traits=person.traits,
        segments=sorted(segments_for(person.traits.model_dump())),
    )


def check_segment(segment: str | None) -> str | None:
    if segment in (None, "all"):
        return None
    if segment not in SEGMENTS:
        raise FlagTownError(
            f"unknown segment {segment!r}; use one of: all, {', '.join(SEGMENTS)}",
            code="bad_request",
            status_code=400,
        )
    return segment


@router.get("", response_model=CitizenPage, summary="Citizens, with their computed segments")
def list_citizens(
    request: Request,
    limit: int = Query(50, ge=1, le=400),
    offset: int = Query(0, ge=0),
    segment: str | None = Query(
        None, description="all, budget_students, slow_network or hindi_readers"
    ),
) -> CitizenPage:
    wanted = check_segment(segment)
    people = [
        citizen_out(p)
        for p in request.app.state.runs.people
        if wanted is None or wanted in segments_for(p.traits.model_dump())
    ]
    return CitizenPage(
        total=len(people),
        limit=limit,
        offset=offset,
        segment=wanted,
        citizens=people[offset : offset + limit],
    )


@router.get(
    "/{citizen_id}",
    response_model=CitizenDetail,
    summary="One citizen and every decision they made",
)
def get_citizen(citizen_id: str, request: Request) -> CitizenDetail:
    manager = request.app.state.runs
    person = next((p for p in manager.people if p.citizen_id == citizen_id), None)
    if person is None:
        raise FlagTownError(f"No citizen {citizen_id}.", code="citizen_not_found", status_code=404)
    decisions = [
        CitizenDecisionOut(
            run_id=run.run_id,
            environment=run.environment,
            mode=run.mode,
            run_status=run.status,
            status=outcome.status,
            variant=outcome.variant,
            decision=outcome.decision,
            items=outcome.items,
            cart_value_inr=outcome.cart_value_inr,
            final_thought=outcome.final_thought,
            reason_tags=outcome.reason_tags,
            created_at=outcome.created_at,
        )
        for run, outcome in manager.repo.citizen_history(citizen_id)
    ]
    return CitizenDetail(**citizen_out(person).model_dump(), decisions=decisions)
