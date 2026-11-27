"""The Mayor's executor (B15.5): runs an approved proposal's commands, and logs every attempt.

- **Flagsmith CLI first.** The proposal's argv runs exactly as the human saw it. Credentials
  come from environment variables (flags/cli_runner.py).
- **Admin API fallback**, only where it's verified (D-026). That's `set_enabled`, which
  toggle_flag uses. The other kinds have no checked API equivalent, so a CLI failure is final
  for them.
- **Dry run**: shows the exact commands and changes nothing.
- **Audit**: every attempt (dry run, CLI, fallback, refusal) writes an `audit_log` row.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from flagtown.config import Settings
from flagtown.core.clock import iso_now
from flagtown.core.redact import mask_secrets
from flagtown.flags.admin import AdminApi
from flagtown.flags.cli_runner import CliResult, run_cli
from flagtown.mayor.proposals import Command
from flagtown.store.models import AuditRow, ProposalRow
from flagtown.store.repo import Repo

CliRunner = Callable[[list[str], Settings], CliResult]


@dataclass
class Attempt:
    command: str
    via: str  # flagsmith-cli | admin-api | dry-run
    outcome: str  # ok | error | dry_run
    detail: str | None = None


@dataclass
class ExecutionReport:
    proposal_id: str
    dry_run: bool
    status: str
    attempts: list[Attempt] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "dry_run": self.dry_run,
            "status": self.status,
            "attempts": [asdict(a) for a in self.attempts],
        }


def _default_cli(args: list[str], settings: Settings) -> CliResult:
    return run_cli(args, settings, timeout=90)


class Executor:
    def __init__(
        self,
        settings: Settings,
        repo: Repo,
        *,
        cli: CliRunner | None = None,
        admin_factory: Callable[[Settings], Any] | None = None,
        env_key: Callable[[str], str] | None = None,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.cli = cli or _default_cli
        self.admin_factory = admin_factory or AdminApi
        self.env_key = env_key

    def audit(
        self,
        row: ProposalRow,
        actor: str,
        action: str,
        outcome: str,
        *,
        command: str | None = None,
        detail: str | None = None,
        dry_run: bool = False,
    ) -> None:
        self.repo.add_audit(
            AuditRow(
                at=iso_now(),
                actor=actor,
                action=action,
                proposal_id=row.id,
                environment=row.environment,
                command=command,
                outcome=outcome,
                detail=mask_secrets(detail)[:1000] if detail else None,
                dry_run=dry_run,
            )
        )

    def run(self, row: ProposalRow, *, actor: str, dry_run: bool) -> ExecutionReport:
        commands = [Command.from_json(c) for c in json.loads(row.commands_json)]
        report = ExecutionReport(row.id, dry_run, row.status)
        for command in commands:
            if dry_run:
                report.attempts.append(Attempt(command.display, "dry-run", "dry_run", "not run"))
                self.audit(
                    row,
                    actor,
                    "execute",
                    "dry_run",
                    command=command.display,
                    detail="dry run: nothing was changed",
                    dry_run=True,
                )
                continue
            result = self.cli(command.argv[1:], self.settings)  # argv[0] is "flagsmith"
            detail = (result.stdout or result.stderr or "").strip()[:500] or None
            outcome = "ok" if result.ok else "error"
            report.attempts.append(Attempt(command.display, "flagsmith-cli", outcome, detail))
            self.audit(row, actor, "execute", outcome, command=command.display, detail=detail)
            if result.ok:
                continue
            if command.fallback is None or not self._fallback(row, actor, command, report):
                report.status = "failed"
                return report
        if not dry_run:
            report.status = "executed"
        return report

    def _fallback(
        self, row: ProposalRow, actor: str, command: Command, report: ExecutionReport
    ) -> bool:
        spec = command.fallback or {}
        label = (
            f"Admin API: set {spec.get('feature')} enabled={spec.get('enabled')} in "
            f"{spec.get('environment')}"
        )
        if spec.get("action") != "set_enabled" or self.env_key is None:
            detail = "no verified Admin API fallback for this command"
            report.attempts.append(Attempt(label, "admin-api", "error", detail))
            self.audit(row, actor, "execute_fallback", "error", command=label, detail=detail)
            return False
        try:
            api = self.admin_factory(self.settings)
            try:
                label = api.set_feature_enabled(
                    self.env_key(spec["environment"]), spec["feature"], bool(spec["enabled"])
                )
            finally:
                api.close()
        except Exception as exc:  # recorded, then the proposal fails
            detail = f"{type(exc).__name__}: {exc}"[:500]
            report.attempts.append(Attempt(label, "admin-api", "error", detail))
            self.audit(row, actor, "execute_fallback", "error", command=label, detail=detail)
            return False
        report.attempts.append(Attempt(label, "admin-api", "ok", "the CLI failed; the API worked"))
        self.audit(row, actor, "execute_fallback", "ok", command=label, detail="CLI failed; API ok")
        return True
