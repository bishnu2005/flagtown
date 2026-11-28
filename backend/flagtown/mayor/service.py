"""MayorService (B15): brief → approve | reject → execute. The API and the CLI share it.

Approval rules (B15.4):
- Only a `pending` proposal can be approved or rejected.
- **Production**, and project-wide changes that reach it (create_followup_flag), need the
  environment name typed exactly: `confirm_environment = "production"` (D-029). For any other
  environment, a typed name has to match if one is given.
- **set_winner_value** also needs `experiment_ended: true`, because the flag stays locked
  while its experiment runs (B8).
A refused approval, like every execution attempt, still writes an audit row.

Time saved (B15.6): each brief records how long it took, next to the documented manual baseline
(`MANUAL_BASELINE_MIN`). That baseline is an estimate, explained in D-027.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import structlog

from flagtown.config import Settings
from flagtown.core.clock import iso_now
from flagtown.core.errors import ConfigError, FlagTownError
from flagtown.core.ids import new_id
from flagtown.mayor.analyze import build_facts
from flagtown.mayor.executor import ExecutionReport, Executor
from flagtown.mayor.memo import MemoWriter, number_violations, render_memo
from flagtown.mayor.proposals import (
    PROJECT_WIDE_KINDS,
    ConfirmationRequired,
    ExperimentNotEnded,
    ProposalConflict,
    ProposalDraft,
    ProposalNotFound,
    build_proposals,
    change_signature,
    check_transition,
    needs_production_confirmation,
)
from flagtown.sim.names import ALL_RUNS, run_names
from flagtown.store.models import AuditRow, MemoRow, ProposalRow, RunRow
from flagtown.store.repo import Repo

log = structlog.get_logger("flagtown.mayor")

ALL_PROPOSALS = 10_000
MAYOR_CLOSED = "mayor:"  # decided_by of a copy the Mayor closed because a newer one replaced it
MANUAL_BASELINE_MIN = 45  # D-027: an estimate of doing the same memo by hand, not a measurement
MANUAL_BASELINE_DECISION = "D-027"  # where that estimate is explained; the memo cites it
FINISHED = ("completed", "stopped")


class MemoNotFound(FlagTownError):
    code = "memo_not_found"
    status_code = 404


@dataclass
class Brief:
    memo: MemoRow
    proposals: list[ProposalRow]


def proposal_json(row: ProposalRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "run_id": row.run_id,
        "memo_id": row.memo_id,
        "kind": row.kind,
        "title": row.title,
        "rationale": row.rationale,
        "environment": row.environment,
        "risk": row.risk,
        "reversible": row.reversible,
        "commands": [c["display"] for c in json.loads(row.commands_json)],
        "status": row.status,
        "created_at": row.created_at,
        "decided_by": row.decided_by,
        "decided_at": row.decided_at,
        "executed_at": row.executed_at,
        "result": json.loads(row.result) if row.result else None,
        "confirm_with": confirmation_text(row.kind, row.environment),
        "needs_experiment_ended": row.kind == "set_winner_value",
    }


def signature_of(row: ProposalRow) -> str:
    argvs = [c["argv"] for c in json.loads(row.commands_json)]
    return change_signature(row.kind, row.environment, argvs)


def confirmation_text(kind: str, environment: str) -> str:
    """What an approver types to confirm (B15.4): "production" for anything that reaches
    Production, otherwise the proposal's own environment."""
    return "production" if needs_production_confirmation(kind, environment) else environment


class MayorService:
    def __init__(
        self,
        settings: Settings,
        repo: Repo,
        runs: Any,
        llm: Any | None = None,
        *,
        cli: Any | None = None,
        env_key: Callable[[str], str] | None = None,
        admin_factory: Any | None = None,
        writer: MemoWriter | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        from flagtown.flags.cli_runner import environment_client_key

        self.settings = settings
        self.repo = repo
        self.runs = runs
        self.env_key = env_key or (lambda env: environment_client_key(settings, env))
        self.writer = writer or MemoWriter(llm)
        self.executor = Executor(
            settings, repo, cli=cli, admin_factory=admin_factory, env_key=self.env_key
        )
        self.clock = clock

    # ------------------------------------------------------------------ helpers

    def _emit(self, run_id: str | None, type_: str, data: dict[str, Any]) -> None:
        channel = self.runs.bus.get(run_id) if run_id else None
        if channel is not None and not channel.closed:
            channel.emit(type_, data)

    def _audit(self, row: ProposalRow | None, actor: str, action: str, outcome: str, detail: str):
        self.repo.add_audit(
            AuditRow(
                at=iso_now(),
                actor=actor,
                action=action,
                proposal_id=row.id if row else None,
                environment=row.environment if row else None,
                outcome=outcome,
                detail=detail[:1000],
            )
        )

    def _safe_env_key(self, environment: str) -> str | None:
        try:
            return self.env_key(environment)
        except (ConfigError, FlagTownError, OSError) as exc:
            log.warning("mayor.no_environment_key", environment=environment, error=str(exc)[:200])
            return None

    def proposal(self, proposal_id: str) -> ProposalRow:
        row = self.repo.get_proposal(proposal_id)
        if row is None:
            raise ProposalNotFound(f"No proposal {proposal_id}.")
        return row

    def memo(self, memo_id: str) -> MemoRow:
        row = self.repo.get_memo(memo_id)
        if row is None:
            raise MemoNotFound(f"No memo {memo_id}.")
        return row

    # ------------------------------------------------------------------ brief

    async def brief(self, run_id: str, *, use_llm: bool = True, actor: str = "mayor") -> Brief:
        from flagtown.sim.runner import RunConflict, RunNotFound

        started = self.clock()
        run = self.repo.get_run(run_id)
        if run is None:
            raise RunNotFound(f"No run {run_id}.")
        if run.status not in FINISHED:
            raise RunConflict(f"{run_id} is {run.status}; the Mayor briefs finished runs only.")
        if run.environment == "production" and run.status != "completed":
            raise RunConflict(  # an official run that never finished is not a result (D-040)
                f"{run_id} is a Production run that {run.status} before every citizen visited; "
                "its results stay unreported."
            )
        s = self.settings
        scenario = self.runs.scenario_for(run_id)
        facts = build_facts(
            run,
            self.repo.outcomes(run_id),
            self.runs.people,
            scenario,
            result=self.repo.latest_flagsmith_result(run_id),
            world=self.runs.recorded_meta(run_id).get("world"),
        )
        label = run_names(self.repo.list_runs(limit=ALL_RUNS)).get(run_id, run_id)
        facts["run"]["label"] = label
        facts["run"]["ref"] = label.split()[-1] if re.fullmatch(r"Run \d+", label) else run_id
        memo_id = new_id("memo")
        facts["memo_id"] = memo_id
        skipped: list[str] = []

        def env_key(environment: str) -> str | None:
            key = self._safe_env_key(environment)
            if key is None:
                skipped.append(environment)
            return key

        drafts = build_proposals(
            facts,
            env_key=env_key,
            festival_flag=s.flagsmith_festival_flag,
            experiment_flag=scenario.experiment.flag,
            project_id=s.flagsmith_project_id,
            followup=scenario.spec.followup,
        )
        self.tidy(actor)
        drafts, reused, not_repeated, replaces = self._without_repeats(drafts, run)
        ids = [new_id("prop") for _ in drafts]
        facts["proposals"] = [
            {**d.describe(pid), "state": "replacing" if replaces.get(i) else "new"}
            for i, (d, pid) in enumerate(zip(drafts, ids, strict=True))
        ] + [{**proposal_json(row), "state": row.status} for row in reused]
        facts["proposals_not_repeated"] = not_repeated
        llm_ok = use_llm and run.mode == "live" and s.llm_provider != "mock" and s.llm_configured
        facts["mayor"] = {
            "duration_s": None,
            "manual_baseline_min": MANUAL_BASELINE_MIN,
            "manual_baseline_decision": MANUAL_BASELINE_DECISION,
            "prompt_version": self.writer.prompt.version,
            "prompt_sha12": self.writer.prompt.sha256[:12],
            "proposals_skipped_without_admin_api": skipped,
        }
        draft = await self.writer.write(
            facts, use_llm=llm_ok, allow_fallback=run.environment == "development"
        )
        facts["mayor"]["duration_s"] = round(self.clock() - started, 1)
        markdown = render_memo(facts, draft.narrative)  # again, now with the duration
        leftover = number_violations(markdown, facts)
        if leftover:  # can't happen for a checked narrative; refuse to store a bad memo anyway
            raise FlagTownError(f"memo failed its own number check: {leftover}")
        created = iso_now()
        stored_facts = {
            **facts,
            "memo": {
                "source": draft.source,
                "model": draft.model,
                "attempts": draft.attempts,
                "rejections": draft.rejections,
                "usage": {"total_tokens": draft.tokens},  # counted in today's budget (D-017)
            },
        }
        memo = self.repo.add_memo(
            MemoRow(
                memo_id=memo_id,
                run_id=run_id,
                markdown=markdown,
                facts_json=json.dumps(stored_facts, ensure_ascii=False),
                model=draft.model,
                source=draft.source,
                created_at=created,
            )
        )
        proposals = [
            self.repo.add_proposal(
                ProposalRow(
                    id=pid,
                    run_id=run_id,
                    memo_id=memo_id,
                    kind=d.kind,
                    title=d.title,
                    rationale=d.rationale,
                    environment=d.environment,
                    risk=d.risk,
                    reversible=d.reversible,
                    commands_json=json.dumps([c.to_json() for c in d.commands], ensure_ascii=False),
                    status="pending",
                    created_at=created,
                )
            )
            for d, pid in zip(drafts, ids, strict=True)
        ]
        for i, pid in enumerate(ids):
            self._close_copies(replaces.get(i, []), pid, actor)
        proposals += reused
        self._audit(
            None,
            actor,
            "brief",
            "created",
            f"run {run_id}: memo {memo_id} ({draft.source}), {len(proposals)} proposals, "
            f"{facts['mayor']['duration_s']} s (manual baseline ≈ {MANUAL_BASELINE_MIN} min)",
        )
        log.info(
            "mayor.brief",
            run_id=run_id,
            memo_id=memo_id,
            source=draft.source,
            proposals=len(proposals),
            duration_s=facts["mayor"]["duration_s"],
            manual_baseline_min=MANUAL_BASELINE_MIN,
        )
        self._emit(run_id, "mayor.memo_ready", {"memo_id": memo_id})
        for row in proposals:
            if row not in reused:
                self._emit(run_id, "proposal.created", {"proposal": proposal_json(row)})
        return Brief(memo, proposals)

    def _without_repeats(
        self, drafts: list[ProposalDraft], run: RunRow
    ) -> tuple[
        list[ProposalDraft], list[ProposalRow], list[dict[str, str]], dict[int, list[ProposalRow]]
    ]:
        """Never two open suggestions for the same change (D-036).

        - Approved and not run yet: reuse it (a person already said yes).
        - Still pending: propose it afresh from this run, and close the older copies as
          replaced (pending → rejected, decided by the Mayor, audited).
        - A project-wide flag that was already created: skip it.
        - Anything else already executed since this run ended: skip it (it's done).
        - Turned down by a person for this same run: skip it (the answer was no).
        """
        earlier: dict[str, list[ProposalRow]] = {}
        for row in self.repo.list_proposals(limit=ALL_PROPOSALS):
            earlier.setdefault(signature_of(row), []).append(row)
        kept: list[ProposalDraft] = []
        reused: list[ProposalRow] = []
        not_repeated: list[dict[str, str]] = []
        replaces: dict[int, list[ProposalRow]] = {}
        for draft in drafts:
            same = earlier.get(draft.signature(), [])
            approved = next((r for r in same if r.status == "approved"), None)
            done = next(
                (
                    r
                    for r in same
                    if r.status == "executed"
                    and (
                        draft.kind in PROJECT_WIDE_KINDS
                        or (r.executed_at or "") >= (run.ended_at or "")
                    )
                ),
                None,
            )
            refused = next(
                (
                    r
                    for r in same
                    if r.status == "rejected"
                    and r.run_id == run.run_id
                    and not (r.decided_by or "").startswith(MAYOR_CLOSED)
                ),
                None,
            )
            if approved is not None:
                reused.append(approved)
            elif done is not None:
                not_repeated.append({"title": draft.title, "why": f"already done ({done.id})"})
            elif refused is not None:
                not_repeated.append({"title": draft.title, "why": f"turned down ({refused.id})"})
            else:
                replaces[len(kept)] = [r for r in same if r.status == "pending"]
                kept.append(draft)
        return kept, reused, not_repeated, replaces

    def _close_copies(self, copies: list[ProposalRow], newer: str, actor: str) -> None:
        for row in copies:
            check_transition(row.status, "rejected")
            updated = self.repo.update_proposal(
                row.id,
                status="rejected",
                decided_by=f"{MAYOR_CLOSED} replaced by {newer}",
                decided_at=iso_now(),
            )
            self._audit(updated, actor, "replace", "replaced", f"same change as {newer}")
            self._emit(updated.run_id, "proposal.updated", {"proposal": proposal_json(updated)})

    def tidy(self, actor: str = "mayor") -> list[str]:
        """Close open copies of the same change left from before D-036: keep the approved one,
        else the newest, and mark the rest replaced. Returns the ids it closed."""
        groups: dict[str, list[ProposalRow]] = {}
        for row in self.repo.list_proposals(limit=ALL_PROPOSALS):
            if row.status in ("pending", "approved"):
                groups.setdefault(signature_of(row), []).append(row)
        closed: list[str] = []
        for rows in groups.values():
            if len(rows) < 2:
                continue
            keep = next((r for r in rows if r.status == "approved"), None) or max(
                rows, key=lambda r: (r.created_at, r.id)
            )
            copies = [r for r in rows if r is not keep and r.status == "pending"]
            self._close_copies(copies, keep.id, actor)
            closed += [r.id for r in copies]
        return closed

    # ------------------------------------------------------------------ decisions

    def approve(
        self,
        proposal_id: str,
        *,
        approver: str,
        confirm_environment: str | None = None,
        experiment_ended: bool = False,
    ) -> ProposalRow:
        row = self.proposal(proposal_id)

        def refuse(error: FlagTownError) -> None:
            self._audit(row, approver, "approve", "refused", str(error))
            raise error

        if row.status != "pending":
            refuse(
                ProposalConflict(f"{proposal_id} is {row.status}; only pending can be approved.")
            )
        typed = confirm_environment.strip() if confirm_environment is not None else None
        if needs_production_confirmation(row.kind, row.environment):
            if typed != "production":
                where = (
                    "This changes Production."
                    if row.environment == "production"
                    else "Flagsmith features are project-wide, so this also reaches Production."
                )
                refuse(
                    ConfirmationRequired(
                        f"{where} Type the environment name exactly "
                        '(confirm_environment: "production") to approve it.'
                    )
                )
        elif typed is not None and typed != row.environment:
            refuse(
                ConfirmationRequired(
                    f"You typed {typed!r}, but this proposal is for {row.environment}."
                )
            )
        if row.kind == "set_winner_value" and not experiment_ended:
            refuse(
                ExperimentNotEnded(
                    "The flag stays locked while its experiment runs. End the experiment in the "
                    "Flagsmith dashboard first (MT-14), then approve with experiment_ended: true."
                )
            )
        check_transition(row.status, "approved")
        updated = self.repo.update_proposal(
            proposal_id, status="approved", decided_by=approver, decided_at=iso_now()
        )
        detail = f"approved; typed {typed!r}" + (
            "; experiment ended (confirmed)" if experiment_ended else ""
        )
        self._audit(updated, approver, "approve", "approved", detail)
        self._emit(updated.run_id, "proposal.updated", {"proposal": proposal_json(updated)})
        return updated

    def reject(self, proposal_id: str, *, approver: str, reason: str | None = None) -> ProposalRow:
        row = self.proposal(proposal_id)
        if row.status != "pending":
            error = ProposalConflict(
                f"{proposal_id} is {row.status}; only pending can be rejected."
            )
            self._audit(row, approver, "reject", "refused", str(error))
            raise error
        check_transition(row.status, "rejected")
        updated = self.repo.update_proposal(
            proposal_id,
            status="rejected",
            decided_by=approver,
            decided_at=iso_now(),
            result=json.dumps({"reason": reason}) if reason else None,
        )
        self._audit(
            updated, approver, "reject", "rejected", f"rejected: {reason or 'no reason given'}"
        )
        self._emit(updated.run_id, "proposal.updated", {"proposal": proposal_json(updated)})
        return updated

    def execute(self, proposal_id: str, *, actor: str, dry_run: bool = False) -> ExecutionReport:
        row = self.proposal(proposal_id)
        allowed = ("pending", "approved") if dry_run else ("approved",)
        if row.status not in allowed:
            error = ProposalConflict(
                f"{proposal_id} is {row.status}; "
                + (
                    "approve it before running it."
                    if row.status == "pending"
                    else "it can't run again."
                )
            )
            self._audit(row, actor, "execute", "refused", str(error))
            raise error
        report = self.executor.run(row, actor=actor, dry_run=dry_run)
        if dry_run:
            return report
        check_transition(row.status, report.status)
        updated = self.repo.update_proposal(
            proposal_id,
            status=report.status,
            executed_at=iso_now(),
            result=json.dumps(report.to_json(), ensure_ascii=False),
        )
        ran = sum(a.outcome == "ok" for a in report.attempts)
        self._audit(
            updated,
            actor,
            "execute",
            report.status,
            f"{report.status}: {ran} of {len(report.attempts)} attempt(s) ok",
        )
        self._emit(updated.run_id, "proposal.updated", {"proposal": proposal_json(updated)})
        log.info("mayor.executed", proposal_id=proposal_id, status=report.status)
        return report
