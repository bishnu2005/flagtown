"""Repository: the only code that reads and writes the database."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, delete, func
from sqlmodel import Session, select

from flagtown.personas.schema import Persona
from flagtown.sim.stats import Outcome
from flagtown.store.models import (
    AuditRow,
    CitizenRow,
    DecisionRow,
    FlagsmithResultRow,
    MemoRow,
    ProposalRow,
    RunRow,
)

_JSON_FIELDS = {
    "segments": "segments_json",
    "items": "items_json",
    "reason_tags": "reason_tags_json",
    "usage": "usage_json",
    "repairs": "repairs_json",
}
_NULLABLE = {"usage", "repairs"}  # stored as NULL when absent, not "[]"


class Repo:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    # ------------------------------------------------------------------ citizens

    def upsert_citizens(self, people: list[Persona]) -> None:
        with Session(self.engine) as session:
            for p in people:
                session.merge(
                    CitizenRow(
                        citizen_id=p.citizen_id,
                        name=p.name,
                        avatar_seed=p.avatar_seed,
                        home_x=p.home_tile[0],
                        home_y=p.home_tile[1],
                        persona_version=p.traits.persona_version,
                        traits_json=json.dumps(p.traits.model_dump(), ensure_ascii=False),
                    )
                )
            session.commit()

    def count_citizens(self) -> int:
        with Session(self.engine) as session:
            return session.exec(select(func.count()).select_from(CitizenRow)).one()

    # ------------------------------------------------------------------ runs

    def create_run(self, row: RunRow) -> None:
        with Session(self.engine) as session:
            session.add(row)
            session.commit()

    def update_run(self, run_id: str, **fields: Any) -> None:
        with Session(self.engine) as session:
            row = session.get(RunRow, run_id)
            if row is None:
                return
            for key, value in fields.items():
                setattr(row, key, value)
            session.add(row)
            session.commit()

    def get_run(self, run_id: str) -> RunRow | None:
        with Session(self.engine) as session:
            return session.get(RunRow, run_id)

    def list_runs(self, limit: int = 100) -> list[RunRow]:
        with Session(self.engine) as session:
            query = select(RunRow).order_by(RunRow.created_at.desc()).limit(limit)  # type: ignore[attr-defined]
            return list(session.exec(query).all())

    # ------------------------------------------------------------------ outcomes

    def add_outcome(self, run_id: str, outcome: Outcome) -> None:
        values = dict(outcome.__dict__)
        for name, column in _JSON_FIELDS.items():
            value = values.pop(name)
            values[column] = (
                None
                if value is None and name in _NULLABLE
                else json.dumps(value, ensure_ascii=False)
            )
        with Session(self.engine) as session:
            # one row per citizen per run: a resumed run replaces the earlier attempt
            session.exec(
                delete(DecisionRow).where(  # type: ignore[call-overload]
                    DecisionRow.run_id == run_id, DecisionRow.citizen_id == outcome.citizen_id
                )
            )
            session.add(DecisionRow(run_id=run_id, **values))
            session.commit()

    def tokens_used_today(self) -> int:
        """LLM tokens spent today (UTC): each decision's stored usage, plus each Mayor memo's."""
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        with Session(self.engine) as session:
            rows = session.exec(
                select(DecisionRow.usage_json).where(DecisionRow.created_at.startswith(today))
            ).all()  # type: ignore[union-attr]
            memos = session.exec(
                select(MemoRow.facts_json).where(MemoRow.created_at.startswith(today))  # type: ignore[union-attr]
            ).all()
        total = 0
        for raw in rows:
            if raw:
                total += int(json.loads(raw).get("total_tokens", 0) or 0)
        for raw in memos:
            usage = (json.loads(raw).get("memo") or {}).get("usage") or {}
            total += int(usage.get("total_tokens", 0) or 0)
        return total

    @staticmethod
    def _outcome(row: DecisionRow) -> Outcome:
        values = row.model_dump(exclude={"id", "run_id"})
        for name, column in _JSON_FIELDS.items():
            raw = values.pop(column)
            values[name] = json.loads(raw) if raw else (None if name in _NULLABLE else [])
        return Outcome(**values)

    def outcome(self, run_id: str, citizen_id: str) -> Outcome | None:
        with Session(self.engine) as session:
            row = session.exec(
                select(DecisionRow).where(
                    DecisionRow.run_id == run_id, DecisionRow.citizen_id == citizen_id
                )
            ).first()
        return None if row is None else self._outcome(row)

    def citizen_history(self, citizen_id: str) -> list[tuple[RunRow, Outcome]]:
        """Every decision this citizen made, with its run, newest run first."""
        with Session(self.engine) as session:
            rows = session.exec(
                select(DecisionRow, RunRow)
                .where(DecisionRow.citizen_id == citizen_id, DecisionRow.run_id == RunRow.run_id)
                .order_by(RunRow.created_at.desc())  # type: ignore[attr-defined]
            ).all()
        return [(run, self._outcome(decision)) for decision, run in rows]

    # ------------------------------------------------------------------ flagsmith results

    def add_flagsmith_result(self, row: FlagsmithResultRow) -> FlagsmithResultRow:
        with Session(self.engine) as session:
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def latest_flagsmith_result(self, run_id: str) -> FlagsmithResultRow | None:
        with Session(self.engine) as session:
            return session.exec(
                select(FlagsmithResultRow)
                .where(FlagsmithResultRow.run_id == run_id)
                .order_by(FlagsmithResultRow.id.desc())  # type: ignore[union-attr]
            ).first()

    def outcomes(self, run_id: str) -> list[Outcome]:
        with Session(self.engine) as session:
            rows = session.exec(
                select(DecisionRow).where(DecisionRow.run_id == run_id).order_by(DecisionRow.id)  # type: ignore[arg-type]
            ).all()
        return [self._outcome(row) for row in rows]

    # ------------------------------------------------------------------ mayor

    def add_memo(self, row: MemoRow) -> MemoRow:
        with Session(self.engine) as session:
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def get_memo(self, memo_id: str) -> MemoRow | None:
        with Session(self.engine) as session:
            return session.get(MemoRow, memo_id)

    def list_memos(self, run_id: str, limit: int = 20) -> list[MemoRow]:
        with Session(self.engine) as session:
            query = (
                select(MemoRow)
                .where(MemoRow.run_id == run_id)
                .order_by(MemoRow.created_at.desc())  # type: ignore[attr-defined]
                .limit(limit)
            )
            return list(session.exec(query).all())

    def add_proposal(self, row: ProposalRow) -> ProposalRow:
        with Session(self.engine) as session:
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def get_proposal(self, proposal_id: str) -> ProposalRow | None:
        with Session(self.engine) as session:
            return session.get(ProposalRow, proposal_id)

    def update_proposal(self, proposal_id: str, **fields: Any) -> ProposalRow:
        with Session(self.engine) as session:
            row = session.get(ProposalRow, proposal_id)
            if row is None:
                raise KeyError(proposal_id)
            for key, value in fields.items():
                setattr(row, key, value)
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def list_proposals(
        self, status: str | None = None, run_id: str | None = None, limit: int = 200
    ) -> list[ProposalRow]:
        with Session(self.engine) as session:
            query = select(ProposalRow)
            if status is not None:
                query = query.where(ProposalRow.status == status)
            if run_id is not None:
                query = query.where(ProposalRow.run_id == run_id)
            query = query.order_by(ProposalRow.created_at.desc()).limit(limit)  # type: ignore[attr-defined]
            return list(session.exec(query).all())

    def add_audit(self, row: AuditRow) -> AuditRow:
        with Session(self.engine) as session:
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def list_audit(self, limit: int = 100, proposal_id: str | None = None) -> list[AuditRow]:
        with Session(self.engine) as session:
            query = select(AuditRow)
            if proposal_id is not None:
                query = query.where(AuditRow.proposal_id == proposal_id)
            query = query.order_by(AuditRow.id.desc()).limit(limit)  # type: ignore[union-attr]
            return list(session.exec(query).all())
