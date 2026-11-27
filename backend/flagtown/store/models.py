"""SQLModel tables (B18): runs, citizens, decisions, memos, proposals, audit_log, flagsmith_results.

JSON-shaped fields are stored as text (`*_json`) to keep SQLite simple and portable.
"""

from __future__ import annotations

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class RunRow(SQLModel, table=True):
    __tablename__ = "runs"

    run_id: str = Field(primary_key=True)
    environment: str = Field(index=True)
    mode: str
    scenario: str
    status: str = Field(index=True)
    population_size: int
    model: str | None = None
    temperature: float | None = None
    prompt_version: str | None = None
    prompt_sha256: str | None = None
    persona_sha256: str
    git_sha: str
    created_at: str
    started_at: str | None = None
    ended_at: str | None = None
    totals_json: str = "{}"
    error: str | None = None


class CitizenRow(SQLModel, table=True):
    __tablename__ = "citizens"

    citizen_id: str = Field(primary_key=True)
    name: str
    avatar_seed: int
    home_x: int
    home_y: int
    persona_version: str
    traits_json: str


class DecisionRow(SQLModel, table=True):
    __tablename__ = "decisions"
    __table_args__ = (UniqueConstraint("run_id", "citizen_id"),)

    id: int | None = Field(default=None, primary_key=True)
    run_id: str = Field(index=True)
    citizen_id: str = Field(index=True)
    identifier: str
    status: str  # decided | excluded | error
    segments_json: str = "[]"
    variant: str | None = None
    variant_key: str | None = None
    language: str | None = None
    banner_text: str | None = None
    decision: str | None = None
    items_json: str = "[]"
    cart_value_inr: int = 0
    glance_thought: str | None = None
    final_thought: str | None = None
    reason_tags_json: str = "[]"
    confidence: float | None = None
    latency_ms: int | None = None
    tracked: bool = False
    excluded_reason: str | None = None
    error_stage: str | None = None
    error_message: str | None = None
    snapshot_sha256: str | None = None
    snapshot_text: str | None = None
    model: str | None = None
    temperature: float | None = None
    prompt_version: str | None = None
    prompt_sha256: str | None = None
    usage_json: str | None = None
    repairs_json: str | None = None  # added for D-028; db.py adds it to older databases
    created_at: str | None = None


class MemoRow(SQLModel, table=True):
    __tablename__ = "memos"

    memo_id: str = Field(primary_key=True)
    run_id: str = Field(index=True)
    markdown: str
    facts_json: str
    model: str | None = None
    source: str
    created_at: str


class ProposalRow(SQLModel, table=True):
    __tablename__ = "proposals"

    id: str = Field(primary_key=True)
    run_id: str | None = Field(default=None, index=True)
    memo_id: str | None = None
    kind: str
    title: str
    rationale: str
    environment: str
    risk: str
    reversible: bool
    commands_json: str
    status: str = Field(index=True)
    created_at: str
    decided_by: str | None = None
    decided_at: str | None = None
    executed_at: str | None = None
    result: str | None = None


class AuditRow(SQLModel, table=True):
    __tablename__ = "audit_log"

    id: int | None = Field(default=None, primary_key=True)
    at: str
    actor: str
    action: str
    proposal_id: str | None = None
    environment: str | None = None
    command: str | None = None
    outcome: str
    detail: str | None = None
    dry_run: bool = False


class FlagsmithResultRow(SQLModel, table=True):
    __tablename__ = "flagsmith_results"

    id: int | None = Field(default=None, primary_key=True)
    run_id: str = Field(index=True)
    experiment_id: int | None = None
    source: str  # flagsmith_api | entered_from_dashboard
    payload_json: str
    recorded_at: str
