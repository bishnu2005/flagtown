"""Gate 6 · the Mayor over the API: brief, the number check end to end, approvals, execution.

The contract cases validate every Mayor route against its response model and the B13 error
envelope. The rules checked:
- Production can't be approved without the typed environment name (HTTP 403).
- set_winner_value can't be approved without experiment_ended (HTTP 403).
- Only legal state moves are allowed (HTTP 409).
- A dry run changes nothing.
- Every attempt writes an audit row.
"""

from __future__ import annotations

import json

import respx
from support.api import ROUTES_BY_PHASE, app_routes, check, check_error, finished_mock_run
from support.llm import LLM_URL, completion
from support.mayor import RUN_ID, store_run

from flagtown.mayor.memo import number_violations
from flagtown.mayor.results import FlagsmithResultIn, record_result

COVERED: set[tuple[str, str]] = set()


def covers(*routes: tuple[str, str]):
    def mark(fn):
        COVERED.update(routes)
        return fn

    return mark


def test_every_phase_6_route_exists_and_is_covered(client) -> None:
    routes = app_routes(client.app)
    assert ROUTES_BY_PHASE[6] <= routes
    assert routes <= set().union(*ROUTES_BY_PHASE.values())
    assert ROUTES_BY_PHASE[6] <= COVERED, sorted(ROUTES_BY_PHASE[6] - COVERED)


BRIEF = "/api/mayor/brief/{run_id}"
APPROVE = "/api/mayor/proposals/{proposal_id}/approve"
REJECT = "/api/mayor/proposals/{proposal_id}/reject"
EXECUTE = "/api/mayor/proposals/{proposal_id}/execute"


def brief(client, run_id: str, **params) -> dict:
    query = "&".join(f"{k}={str(v).lower()}" for k, v in params.items())
    response = client.post(f"/api/mayor/brief/{run_id}" + (f"?{query}" if query else ""))
    return check(client, "POST", BRIEF, response, 201)


def by_kind(body: dict, kind: str) -> dict:
    return next(p for p in body["proposals"] if p["kind"] == kind)


@covers(("POST", BRIEF), ("GET", "/api/mayor/memos/{memo_id}"))
def test_brief_of_a_mock_run_uses_the_template_and_passes_the_number_check(client) -> None:
    run_id = finished_mock_run(client, 12)
    body = brief(client, run_id)
    memo = body["memo"]
    assert memo["source"] == "template" and memo["model"] is None  # mock runs spend no tokens
    assert memo["run_id"] == run_id
    assert number_violations(memo["markdown"], memo["facts"]) == []
    stats = client.get(f"/api/runs/{run_id}/stats").json()
    for variant, block in stats["variants"].items():
        facts_block = memo["facts"]["local"]["variants"][variant]
        assert (facts_block["exposures"], facts_block["conversions"]) == (
            block["exposures"],
            block["conversions"],
        )
    assert {p["kind"] for p in body["proposals"]} <= {"create_followup_flag", "toggle_flag"}
    assert all(p["status"] == "pending" for p in body["proposals"])
    fetched = check(
        client,
        "GET",
        "/api/mayor/memos/{memo_id}",
        client.get(f"/api/mayor/memos/{memo['memo_id']}"),
    )
    assert fetched["markdown"] == memo["markdown"]
    check_error(client.get("/api/mayor/memos/memo_20261127-0000_none"), 404, "memo_not_found")


NARRATIVE = {
    "verdict": "combo_first converted more often in this small run, but with no official Flagsmith result yet it is directional only.",
    "why": "Citizens who left mostly said the menu was over their budget.",
    "surprise": "Some citizens believed the combo was cheaper than its parts.",
    "caveats": "These are synthetic citizens, not people.",
    "next_steps": "The proposed actions wait for a human to approve them.",
}


@respx.mock
@covers(("POST", BRIEF))
def test_brief_of_a_live_run_uses_the_llm_narrative_when_it_passes(client) -> None:
    store_run(client.app.state.repo)
    route = respx.post(f"{LLM_URL}/chat/completions").respond(
        200, json=completion(NARRATIVE).json()
    )
    memo = brief(client, RUN_ID)["memo"]
    assert route.call_count == 1
    assert memo["source"] == "llm" and memo["model"] == "test-model"
    assert NARRATIVE["why"] in memo["markdown"]
    assert number_violations(memo["markdown"], memo["facts"]) == []
    sent = json.loads(route.calls.last.request.content)
    assert sent["response_format"] == {"type": "json_object"}


@respx.mock
@covers(("POST", BRIEF))
def test_a_narrative_with_an_invented_number_is_regenerated_then_replaced(client) -> None:
    store_run(client.app.state.repo)
    invented = {**NARRATIVE, "verdict": "Conversion jumped by 42% overnight."}
    route = respx.post(f"{LLM_URL}/chat/completions").respond(200, json=completion(invented).json())
    memo = brief(client, RUN_ID)["memo"]
    assert route.call_count == 3  # the first try plus 2 regenerations, then the template
    assert memo["source"] == "template_fallback"
    assert "jumped by" not in memo["markdown"]
    rejections = memo["facts"]["memo"]["rejections"]
    assert len(rejections) == 3 and all("42" in r["reason"] for r in rejections)
    second = json.loads(route.calls[1].request.content)["messages"]
    assert "numbers not in FACTS: 42" in second[-1]["content"]  # the reason went back to the LLM


@covers(("POST", BRIEF))
def test_brief_errors(client) -> None:
    check_error(client.post("/api/mayor/brief/run_20261127-0000_dev_none"), 404, "run_not_found")
    store_run(client.app.state.repo, run_id="run_20261127-0000_dev_runn", status="running")
    check_error(client.post("/api/mayor/brief/run_20261127-0000_dev_runn"), 409, "run_conflict")


@covers(("GET", "/api/mayor/proposals"))
def test_list_proposals(client) -> None:
    run_id = finished_mock_run(client, 6)
    body = brief(client, run_id)
    listed = check(
        client, "GET", "/api/mayor/proposals", client.get("/api/mayor/proposals?status=pending")
    )
    assert {p["id"] for p in body["proposals"]} <= {p["id"] for p in listed}
    assert all(p["status"] == "pending" for p in listed)
    assert (
        check(
            client,
            "GET",
            "/api/mayor/proposals",
            client.get("/api/mayor/proposals?status=executed"),
        )
        == []
    )
    check_error(client.get("/api/mayor/proposals?status=bogus"), 400, "bad_request")


def production_brief(client) -> dict:
    run_id = store_run(
        client.app.state.repo, run_id="run_20261127-0000_prod_test", environment="production"
    )
    record_result(
        client.app.state.repo,
        run_id,
        FlagsmithResultIn(
            variants={
                "a_la_carte": {"exposures": 200, "conversions": 90},
                "combo_first": {"exposures": 200, "conversions": 110},
            },
            win_probability={"combo_first": 0.97},
        ),
    )
    return brief(client, run_id, use_llm=False)


@covers(("POST", APPROVE))
def test_production_needs_the_typed_environment_and_experiment_ended(client) -> None:
    body = production_brief(client)
    winner = by_kind(body, "set_winner_value")
    assert winner["environment"] == "production"
    url = f"/api/mayor/proposals/{winner['id']}/approve"
    for payload in (
        {"approver": "asha"},  # no typed confirmation
        {"approver": "asha", "confirm_environment": "Production"},  # must be exact
        {"approver": "asha", "confirm_environment": "development"},
    ):
        check_error(client.post(url, json=payload), 403, "confirmation_required")
    typed = {"approver": "asha", "confirm_environment": "production"}
    check_error(client.post(url, json=typed), 403, "experiment_not_ended")
    approved = check(
        client, "POST", APPROVE, client.post(url, json={**typed, "experiment_ended": True})
    )
    assert approved["status"] == "approved" and approved["decided_by"] == "asha"
    audit = client.get("/api/audit?limit=20").json()
    outcomes = [r["outcome"] for r in audit if r["proposal_id"] == winner["id"]]
    assert outcomes.count("refused") == 4 and outcomes.count("approved") == 1


@covers(("POST", APPROVE), ("POST", REJECT))
def test_only_legal_moves_through_the_api(client) -> None:
    body = brief(client, store_run(client.app.state.repo), use_llm=False)  # several leave reasons
    toggle, followup = by_kind(body, "toggle_flag"), by_kind(body, "create_followup_flag")
    approve_url = f"/api/mayor/proposals/{toggle['id']}/approve"
    check_error(
        client.post(approve_url, json={"approver": "asha", "confirm_environment": "production"}),
        403,
        "confirmation_required",
    )
    ok = check(
        client,
        "POST",
        APPROVE,
        client.post(approve_url, json={"approver": "asha", "confirm_environment": "development"}),
    )
    assert ok["status"] == "approved"
    check_error(client.post(approve_url, json={"approver": "asha"}), 409, "proposal_conflict")
    reject_url = f"/api/mayor/proposals/{followup['id']}/reject"
    rejected = check(
        client,
        "POST",
        REJECT,
        client.post(reject_url, json={"approver": "ravi", "reason": "later"}),
    )
    assert rejected["status"] == "rejected" and rejected["result"] == {"reason": "later"}
    check_error(client.post(reject_url, json={"approver": "ravi"}), 409, "proposal_conflict")
    check_error(
        client.post(f"/api/mayor/proposals/{followup['id']}/approve", json={"approver": "ravi"}),
        409,
        "proposal_conflict",
    )
    check_error(
        client.post("/api/mayor/proposals/prop_none/approve", json={"approver": "x"}),
        404,
        "proposal_not_found",
    )
    check_error(client.post(approve_url, json={"approver": ""}), 422, "validation_error")


@covers(("POST", EXECUTE), ("GET", "/api/audit"))
def test_execute_dry_run_then_for_real(client, fake_cli) -> None:
    body = brief(client, finished_mock_run(client, 6))
    toggle = by_kind(body, "toggle_flag")
    url = f"/api/mayor/proposals/{toggle['id']}/execute"
    check_error(client.post(url, json={"actor": "asha"}), 409, "proposal_conflict")  # not approved

    preview = check(
        client, "POST", EXECUTE, client.post(url, json={"actor": "asha", "dry_run": True})
    )
    assert preview["dry_run"] is True and fake_cli.calls == []  # nothing ran
    assert [a["command"] for a in preview["attempts"]] == toggle["commands"]
    assert preview["proposal"]["status"] == "pending"

    client.post(
        f"/api/mayor/proposals/{toggle['id']}/approve",
        json={"approver": "asha", "confirm_environment": "development"},
    )
    done = check(client, "POST", EXECUTE, client.post(url, json={"actor": "asha"}))
    assert done["proposal"]["status"] == "executed" and done["dry_run"] is False
    assert fake_cli.calls == [
        [
            "flag",
            "update",
            "stall_festival_banner",
            "--enable",
            "--yes",
            "--environment",
            "KEYDEVELOPMENT",
        ]
    ]
    check_error(client.post(url, json={"actor": "asha"}), 409, "proposal_conflict")  # once only

    audit = check(client, "GET", "/api/audit", client.get("/api/audit?limit=50"))
    mine = [r for r in audit if r["proposal_id"] == toggle["id"]]
    assert [(r["action"], r["outcome"], r["dry_run"]) for r in reversed(mine)] == [
        ("execute", "refused", False),
        ("execute", "dry_run", True),
        ("approve", "approved", False),
        ("execute", "ok", False),
        ("execute", "executed", False),  # the summary row: the audit log says executed
        ("execute", "refused", False),
    ]
    assert any(r["action"] == "brief" for r in audit)
    check_error(client.get("/api/audit?limit=0"), 422, "validation_error")


@respx.mock
def test_memo_tokens_count_toward_todays_budget(client) -> None:
    """D-017: the daily budget also counts the Mayor's LLM calls, across restarts."""
    repo = client.app.state.repo
    store_run(repo)
    before = repo.tokens_used_today()
    respx.post(f"{LLM_URL}/chat/completions").respond(
        200, json=completion({**NARRATIVE, "verdict": "Up 42%."}, total=150).json()
    )
    memo = brief(client, RUN_ID)["memo"]
    assert memo["source"] == "template_fallback"  # 3 attempts, all rejected
    assert memo["facts"]["memo"]["usage"] == {"total_tokens": 450}
    assert repo.tokens_used_today() == before + 450
