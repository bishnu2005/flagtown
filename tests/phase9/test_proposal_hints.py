"""Proposals tell a UI what approving them takes, so no client copies the rules (B15.4).

`confirm_with` is the exact text to type as confirm_environment: "production" for anything that
reaches Production (Production proposals and project-wide ones), otherwise the proposal's own
environment. `needs_experiment_ended` is true for set_winner_value (MT-14 first).
"""

from __future__ import annotations

import json

from support.api import check, check_error

from flagtown.mayor.service import confirmation_text, proposal_json
from flagtown.sim.replay import SAMPLES_DIR
from flagtown.store.models import ProposalRow

DEMO_ID = json.loads((SAMPLES_DIR / "demo-run" / "run.json").read_text(encoding="utf-8"))["run_id"]


def row(kind: str, environment: str) -> ProposalRow:
    return ProposalRow(
        id="prop_x",
        kind=kind,
        title="t",
        rationale="r",
        environment=environment,
        risk="low",
        reversible=True,
        commands_json=json.dumps([{"display": "flagsmith --help"}]),
        status="pending",
        created_at="2026-11-28T00:00:00Z",
    )


def test_the_hints_follow_the_approval_rules() -> None:
    assert confirmation_text("toggle_flag", "development") == "development"
    assert confirmation_text("toggle_flag", "production") == "production"
    assert confirmation_text("create_followup_flag", "project") == "production"
    assert confirmation_text("set_winner_value", "production") == "production"
    winner = proposal_json(row("set_winner_value", "production"))
    assert winner["confirm_with"] == "production" and winner["needs_experiment_ended"] is True
    toggle = proposal_json(row("toggle_flag", "development"))
    assert toggle["confirm_with"] == "development" and toggle["needs_experiment_ended"] is False


def test_typing_exactly_the_hint_approves_and_anything_else_is_refused(client) -> None:
    client.post(f"/api/samples/{DEMO_ID}/import")
    brief = client.post(f"/api/mayor/brief/{DEMO_ID}", params={"use_llm": "false"})
    assert brief.status_code == 201, brief.text
    proposals = brief.json()["proposals"]
    assert proposals
    for proposal in proposals:
        assert proposal["confirm_with"] == confirmation_text(
            proposal["kind"], proposal["environment"]
        )
        path = f"/api/mayor/proposals/{proposal['id']}/approve"
        wrong = "production" if proposal["confirm_with"] != "production" else "development"
        refused = client.post(path, json={"approver": "test", "confirm_environment": wrong})
        assert refused.status_code in (403, 422), refused.text
        check_error(refused, refused.status_code)
        ok = client.post(
            path, json={"approver": "test", "confirm_environment": proposal["confirm_with"]}
        )
        body = check(client, "POST", "/api/mayor/proposals/{proposal_id}/approve", ok)
        assert body["status"] == "approved"
