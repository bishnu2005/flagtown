"""Gate 6 · the executor: dry-run changes nothing; CLI first, verified Admin API fallback; every
attempt writes an audit row."""

from __future__ import annotations

import json

import httpx
import respx
from support.mayor import FakeAdmin, FakeCli

from flagtown.flags.admin import AdminApi
from flagtown.mayor.executor import Executor
from flagtown.mayor.proposals import Command
from flagtown.store.db import make_engine
from flagtown.store.models import ProposalRow
from flagtown.store.repo import Repo

TOGGLE = Command(
    [
        "flagsmith",
        "flag",
        "update",
        "stall_festival_banner",
        "--enable",
        "--yes",
        "--environment",
        "K",
    ],
    fallback={
        "action": "set_enabled",
        "environment": "development",
        "feature": "stall_festival_banner",
        "enabled": True,
    },
)
CREATE = Command(["flagsmith", "feature", "create", "stall_followup_x", "--value", "current_menu"])
VARIANT = Command(["flagsmith", "feature", "variant", "add", "stall_followup_x", "--key", "a"])


def proposal(repo: Repo, commands: list[Command], status: str = "approved") -> ProposalRow:
    return repo.add_proposal(
        ProposalRow(
            id="prop_20261127-1700_exe1",
            kind="toggle_flag",
            title="t",
            rationale="r",
            environment="development",
            risk="low",
            reversible=True,
            commands_json=json.dumps([c.to_json() for c in commands]),
            status=status,
            created_at="2026-11-27T17:00:00.000000Z",
        )
    )


def make(settings, cli, admin=None) -> tuple[Executor, Repo]:
    repo = Repo(make_engine(settings.database_url))
    executor = Executor(
        settings,
        repo,
        cli=cli,
        admin_factory=(lambda s: admin) if admin else None,
        env_key=lambda env: f"KEY{env.upper()}",
    )
    return executor, repo


def test_dry_run_shows_exact_commands_and_changes_nothing(settings) -> None:
    cli = FakeCli()
    executor, repo = make(settings, cli)
    row = proposal(repo, [CREATE, VARIANT], status="pending")
    report = executor.run(row, actor="tester", dry_run=True)
    assert cli.calls == []  # nothing ran
    assert [a.command for a in report.attempts] == [CREATE.display, VARIANT.display]
    assert {a.outcome for a in report.attempts} == {"dry_run"}
    assert report.status == "pending"
    audit = repo.list_audit()
    assert len(audit) == 2 and all(r.dry_run and r.outcome == "dry_run" for r in audit)


def test_cli_success_runs_the_argv_verbatim_and_audits_each_command(settings) -> None:
    cli = FakeCli()
    executor, repo = make(settings, cli)
    report = executor.run(proposal(repo, [CREATE, VARIANT]), actor="tester", dry_run=False)
    assert report.status == "executed"
    assert cli.calls == [CREATE.argv[1:], VARIANT.argv[1:]]
    audit = list(reversed(repo.list_audit()))
    assert [(r.action, r.outcome, r.command) for r in audit] == [
        ("execute", "ok", CREATE.display),
        ("execute", "ok", VARIANT.display),
    ]


def test_cli_failure_falls_back_to_the_admin_api_when_verified(settings) -> None:
    admin = FakeAdmin()
    executor, repo = make(settings, FakeCli(fail=True), admin)
    report = executor.run(proposal(repo, [TOGGLE]), actor="tester", dry_run=False)
    assert report.status == "executed"
    assert admin.calls == [("KEYDEVELOPMENT", "stall_festival_banner", True)]
    assert [(a.via, a.outcome) for a in report.attempts] == [
        ("flagsmith-cli", "error"),
        ("admin-api", "ok"),
    ]
    audit = list(reversed(repo.list_audit()))
    assert [(r.action, r.outcome) for r in audit] == [
        ("execute", "error"),
        ("execute_fallback", "ok"),
    ]


def test_both_paths_failing_marks_the_proposal_failed(settings) -> None:
    executor, repo = make(settings, FakeCli(fail=True), FakeAdmin(fail=True))
    report = executor.run(proposal(repo, [TOGGLE]), actor="tester", dry_run=False)
    assert report.status == "failed"
    assert [(r.action, r.outcome) for r in reversed(repo.list_audit())] == [
        ("execute", "error"),
        ("execute_fallback", "error"),
    ]


def test_no_fallback_means_the_first_failure_stops_the_run(settings) -> None:
    cli = FakeCli(fail=True)
    executor, repo = make(settings, cli)
    report = executor.run(proposal(repo, [CREATE, VARIANT]), actor="tester", dry_run=False)
    assert report.status == "failed" and cli.calls == [CREATE.argv[1:]]  # the second never ran
    assert len(repo.list_audit()) == 1


ADMIN = "https://api.flagsmith.com"


@respx.mock
def test_admin_fallback_uses_the_versioning_api_and_keeps_the_value(settings_factory) -> None:
    settings = settings_factory(FLAGSMITH_ADMIN_API_KEY="admin." + "Kx9Pq2Lm" * 4)
    value = {
        "type": "unicode",
        "string_value": "🪔 banner",
        "integer_value": None,
        "boolean_value": None,
    }
    respx.get(f"{ADMIN}/api/v1/environments/CLIENTKEY/").respond(
        json={"id": 11, "use_v2_feature_versioning": True}
    )
    respx.get(f"{ADMIN}/api/v1/projects/56798/features/").respond(
        json={"results": [{"id": 22, "name": "stall_festival_banner"}]}
    )
    base = f"{ADMIN}/api/v1/environments/11/features/22/versions/"
    respx.get(base).respond(
        json={
            "results": [
                {"uuid": "new", "is_live": True, "live_from": "2026-11-27T16:42:59Z"},
                {"uuid": "old", "is_live": True, "live_from": "2026-11-27T16:00:00Z"},
                {"uuid": "draft", "is_live": False, "live_from": None},
            ]
        }
    )
    respx.get(f"{base}new/featurestates/").respond(
        json=[
            {"id": 1, "enabled": False, "feature_state_value": value, "feature_segment": None},
            {"id": 2, "enabled": True, "feature_state_value": value, "feature_segment": 5},
        ]
    )
    created = respx.post(base).respond(201, json={"uuid": "v3"})
    api = AdminApi(settings)
    done = api.set_feature_enabled("CLIENTKEY", "stall_festival_banner", True)
    api.close()
    assert done.startswith("POST /api/v1/environments/11/features/22/versions/")
    body = json.loads(created.calls.last.request.content)
    assert body == {
        "publish_immediately": True,
        "feature_states_to_update": [
            {"feature_segment": None, "enabled": True, "feature_state_value": value}
        ],
    }
    auth = created.calls.last.request.headers["authorization"]
    assert auth.startswith("Api-Key ")


@respx.mock
def test_admin_fallback_patches_feature_states_without_versioning(settings_factory) -> None:
    settings = settings_factory(FLAGSMITH_ADMIN_API_KEY="admin." + "Kx9Pq2Lm" * 4)
    respx.get(f"{ADMIN}/api/v1/environments/CLIENTKEY/").respond(
        json={"id": 11, "use_v2_feature_versioning": False}
    )
    respx.get(f"{ADMIN}/api/v1/projects/56798/features/").respond(
        json={"results": [{"id": 22, "name": "stall_festival_banner"}]}
    )
    respx.get(f"{ADMIN}/api/v1/environments/CLIENTKEY/featurestates/").respond(
        json={"results": [{"id": 77, "feature": 22, "enabled": True}]}
    )
    patched = respx.patch(f"{ADMIN}/api/v1/environments/CLIENTKEY/featurestates/77/").respond(
        json={"id": 77, "enabled": False}
    )
    api = AdminApi(settings)
    api.set_feature_enabled("CLIENTKEY", "stall_festival_banner", False)
    api.close()
    assert json.loads(patched.calls.last.request.content) == {"enabled": False}
    assert isinstance(patched.calls.last.response, httpx.Response)
