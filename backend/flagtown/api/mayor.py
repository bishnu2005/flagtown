"""Mayor API (B13, B15): brief a run, read memos and proposals, approve/reject/execute, audit log.

`POST /api/mayor/proposals/{id}/execute` isn't in B13's table. It's added because approving
and running are deliberately two separate steps, so a human can approve, dry-run and then run
(D-026).
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from flagtown.core.errors import FlagTownError
from flagtown.mayor.service import MayorService, proposal_json
from flagtown.store.models import AuditRow, MemoRow

router = APIRouter(tags=["mayor"])

ProposalStatus = Literal["pending", "approved", "rejected", "executed", "failed"]


class MemoOut(BaseModel):
    memo_id: str
    run_id: str
    markdown: str
    facts: dict[str, Any]
    created_at: str
    source: Literal["llm", "template_fallback", "template"]
    model: str | None


class ProposalOut(BaseModel):
    id: str
    run_id: str | None
    memo_id: str | None
    kind: Literal["set_winner_value", "create_followup_flag", "toggle_flag"]
    title: str
    rationale: str
    environment: str
    risk: str
    reversible: bool
    commands: list[str] = Field(description="Exact commands, verbatim: what runs is what you see")
    status: ProposalStatus
    created_at: str
    decided_by: str | None
    decided_at: str | None
    executed_at: str | None
    result: dict[str, Any] | None
    confirm_with: str = Field(
        description="What the approver types as confirm_environment to approve it (B15.4)"
    )
    needs_experiment_ended: bool = Field(
        description="Approval needs experiment_ended: true (the experiment was ended, MT-14)"
    )


class BriefResponse(BaseModel):
    memo: MemoOut
    proposals: list[ProposalOut]


class ApproveRequest(BaseModel):
    approver: str = Field(min_length=1, max_length=80)
    confirm_environment: str | None = Field(
        None, description="The proposal's environment, typed; required (exactly) for production"
    )
    experiment_ended: bool = Field(
        False, description="Required true for set_winner_value: the experiment has ended (MT-14)"
    )


class RejectRequest(BaseModel):
    approver: str = Field(min_length=1, max_length=80)
    reason: str | None = Field(None, max_length=500)


class ExecuteRequest(BaseModel):
    actor: str = Field(min_length=1, max_length=80)
    dry_run: bool = False


class AttemptOut(BaseModel):
    command: str
    via: Literal["flagsmith-cli", "admin-api", "dry-run"]
    outcome: Literal["ok", "error", "dry_run"]
    detail: str | None


class ExecutionOut(BaseModel):
    proposal: ProposalOut
    dry_run: bool
    attempts: list[AttemptOut]


class AuditOut(BaseModel):
    id: int
    at: str
    actor: str
    action: str
    proposal_id: str | None
    environment: str | None
    command: str | None
    outcome: str
    detail: str | None
    dry_run: bool


def memo_out(row: MemoRow) -> MemoOut:
    return MemoOut(
        memo_id=row.memo_id,
        run_id=row.run_id,
        markdown=row.markdown,
        facts=json.loads(row.facts_json),
        created_at=row.created_at,
        source=row.source,  # type: ignore[arg-type]
        model=row.model,
    )


def audit_out(row: AuditRow) -> AuditOut:
    return AuditOut(**row.model_dump())


def _mayor(request: Request) -> MayorService:
    return request.app.state.mayor


@router.post(
    "/api/mayor/brief/{run_id}",
    status_code=201,
    response_model=BriefResponse,
    summary="Generate the Mayor's memo and proposals for a finished run",
)
async def brief(
    run_id: str, request: Request, use_llm: bool = Query(True, description="false: template only")
) -> BriefResponse:
    result = await _mayor(request).brief(run_id, use_llm=use_llm, actor="api")
    return BriefResponse(
        memo=memo_out(result.memo),
        proposals=[ProposalOut(**proposal_json(p)) for p in result.proposals],
    )


@router.get("/api/mayor/memos", response_model=list[MemoOut], summary="A run's memos, newest first")
async def list_memos(
    request: Request, run_id: str = Query(description="The run the memos are about")
) -> list[MemoOut]:
    return [memo_out(row) for row in _mayor(request).repo.list_memos(run_id)]


@router.get("/api/mayor/memos/{memo_id}", response_model=MemoOut, summary="One memo")
async def get_memo(memo_id: str, request: Request) -> MemoOut:
    return memo_out(_mayor(request).memo(memo_id))


@router.get(
    "/api/mayor/proposals", response_model=list[ProposalOut], summary="Proposals, newest first"
)
async def list_proposals(
    request: Request,
    status: str | None = Query(None, description="pending, approved, rejected, executed or failed"),
    run_id: str | None = Query(None),
) -> list[ProposalOut]:
    if status is not None and status not in ProposalStatus.__args__:  # type: ignore[attr-defined]
        raise FlagTownError(
            f"unknown status {status!r}; use pending, approved, rejected, executed or failed",
            code="bad_request",
            status_code=400,
        )
    rows = _mayor(request).repo.list_proposals(status=status, run_id=run_id)
    return [ProposalOut(**proposal_json(r)) for r in rows]


@router.post(
    "/api/mayor/proposals/{proposal_id}/approve",
    response_model=ProposalOut,
    summary="Approve (Production needs the typed environment name)",
)
async def approve(proposal_id: str, body: ApproveRequest, request: Request) -> ProposalOut:
    row = _mayor(request).approve(
        proposal_id,
        approver=body.approver,
        confirm_environment=body.confirm_environment,
        experiment_ended=body.experiment_ended,
    )
    return ProposalOut(**proposal_json(row))


@router.post(
    "/api/mayor/proposals/{proposal_id}/reject", response_model=ProposalOut, summary="Reject"
)
async def reject(proposal_id: str, body: RejectRequest, request: Request) -> ProposalOut:
    row = _mayor(request).reject(proposal_id, approver=body.approver, reason=body.reason)
    return ProposalOut(**proposal_json(row))


@router.post(
    "/api/mayor/proposals/{proposal_id}/execute",
    response_model=ExecutionOut,
    summary="Run an approved proposal (dry_run: show the exact commands, change nothing)",
)
async def execute(proposal_id: str, body: ExecuteRequest, request: Request) -> ExecutionOut:
    mayor = _mayor(request)
    report = await asyncio.to_thread(
        mayor.execute, proposal_id, actor=body.actor, dry_run=body.dry_run
    )
    return ExecutionOut(
        proposal=ProposalOut(**proposal_json(mayor.proposal(proposal_id))),
        dry_run=report.dry_run,
        attempts=[AttemptOut(**a.__dict__) for a in report.attempts],
    )


@router.get("/api/audit", response_model=list[AuditOut], summary="Audit log, newest first")
async def audit(request: Request, limit: int = Query(100, ge=1, le=500)) -> list[AuditOut]:
    return [audit_out(r) for r in _mayor(request).repo.list_audit(limit=limit)]
