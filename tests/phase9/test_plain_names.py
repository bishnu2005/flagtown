"""Names people can read (D-036): runs are "Run 3", the memo says "A la carte" and "fits budget",
and the Mayor doesn't propose the same change twice.
"""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

from support.api import check, wait_for_status
from support.mayor import dev_facts

from flagtown.mayor.memo import render_memo, template_narrative
from flagtown.sim.names import resolve_run, run_names
from flagtown.sim.replay import SAMPLES_DIR
from flagtown.store.models import ProposalRow

DEMO_ID = json.loads((SAMPLES_DIR / "demo-run" / "run.json").read_text(encoding="utf-8"))["run_id"]
EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿⭐️]")


def row(run_id: str, created: str, mode: str = "live") -> SimpleNamespace:
    return SimpleNamespace(run_id=run_id, created_at=created, mode=mode)


ROWS = [
    row("run_b", "2026-11-28T02:00:00Z"),
    row("run_mock", "2026-11-28T01:00:00Z", "mock"),
    row("run_a", "2026-11-27T20:00:00Z"),
    row("run_sample", "2026-11-27T18:00:00Z"),
    row("run_c", "2026-11-28T05:00:00Z"),
]
SAMPLES = {"run_sample": "Recording: demo run"}


def test_runs_are_numbered_in_order_with_tests_and_recordings_apart() -> None:
    assert run_names(ROWS, SAMPLES) == {
        "run_a": "Run 1",
        "run_b": "Run 2",
        "run_c": "Run 3",
        "run_mock": "Test run 1",
        "run_sample": "Recording: demo run",
    }


def test_a_run_can_be_named_the_way_people_say_it() -> None:
    for ref, expected in [
        ("run_b", "run_b"),
        ("2", "run_b"),
        ("Run 2", "run_b"),
        ("run3", "run_c"),
        ("test run 1", "run_mock"),
        ("latest", "run_c"),
        ("recording: demo run", "run_sample"),
    ]:
        assert resolve_run(ref, ROWS, SAMPLES) == expected, ref
    assert resolve_run("9", ROWS, SAMPLES) is None


def test_the_api_names_runs_and_recordings(client) -> None:
    started = client.post(
        "/api/runs", json={"environment": "development", "population_size": 4, "mode": "mock"}
    )
    run_id = started.json()["run_id"]
    assert wait_for_status(client, run_id)["label"] == "Test run 1"
    client.post(f"/api/samples/{DEMO_ID}/import")
    listed = {r["run_id"]: r["label"] for r in client.get("/api/runs").json()}
    assert listed == {run_id: "Test run 1", DEMO_ID: "Recording: demo run"}
    samples = check(client, "GET", "/api/samples", client.get("/api/samples"))
    assert {s["label"] for s in samples} >= {"Recording: demo run"}


def prose(markdown: str) -> str:
    """The memo without code (commands, flag keys, ids keep their exact spelling)."""
    return re.sub(r"`[^`]*`", "", markdown)


def test_the_memo_uses_plain_names_and_no_emoji() -> None:
    facts = dev_facts()
    facts["run"]["label"] = "Run 7"
    facts["run"]["ref"] = "7"
    text = render_memo(facts, template_narrative(facts))
    assert text.startswith("# Mayor's memo · Combo-first menu · Run 7\n")
    assert "flagtown results fetch 7" in text
    words = prose(text)
    for key in ("a_la_carte", "combo_first", "add_to_cart", "fits_budget", "felt_pushy"):
        assert key not in words, key
    assert "A la carte" in words and "Combo first" in words
    assert not EMOJI.search(text), EMOJI.search(text)


def test_an_llm_narrative_with_raw_keys_reads_plainly() -> None:
    from flagtown.mayor.memo import Narrative

    facts = dev_facts()
    raw = Narrative(
        verdict="combo_first converted more than `a_la_carte`, but it's uncertain.",
        why="People who saw a_la_carte said over_budget; combo_first got easy_choice.",
        surprise="Nobody said felt_pushy.",
        caveats="Small.",
        next_steps="Approve the toggle.",
    )
    words = prose(render_memo(facts, raw))
    assert "Combo first converted more than A la carte" in words
    for key in ("a_la_carte", "combo_first", "over_budget", "easy_choice", "felt_pushy"):
        assert key not in words, key


def brief(client) -> dict:
    response = client.post(f"/api/mayor/brief/{DEMO_ID}", params={"use_llm": "false"})
    assert response.status_code == 201, response.text
    return response.json()


def open_ones(client) -> list[dict]:
    return [
        p
        for p in client.get("/api/mayor/proposals").json()
        if p["status"] in ("pending", "approved")
    ]


def test_a_new_memo_replaces_its_waiting_copies_so_one_stays_open(client) -> None:
    client.post(f"/api/samples/{DEMO_ID}/import")
    first = brief(client)
    assert first["proposals"], "the sample gets at least one proposal"
    second = brief(client)
    assert {p["id"] for p in second["proposals"]}.isdisjoint({p["id"] for p in first["proposals"]})
    assert sorted(p["id"] for p in open_ones(client)) == sorted(
        p["id"] for p in second["proposals"]
    )
    everything = {p["id"]: p for p in client.get("/api/mayor/proposals").json()}
    for old in first["proposals"]:
        closed = everything[old["id"]]
        assert closed["status"] == "rejected" and closed["decided_by"].startswith(
            "mayor: replaced by "
        )
    assert "replaces an earlier copy of the same suggestion" in second["memo"]["markdown"]
    audit = client.get("/api/audit").json()
    assert sum(row["action"] == "replace" for row in audit) == len(first["proposals"])


def test_an_approved_suggestion_is_reused_not_replaced(client) -> None:
    client.post(f"/api/samples/{DEMO_ID}/import")
    first = brief(client)
    chosen = first["proposals"][0]
    approved = client.post(
        f"/api/mayor/proposals/{chosen['id']}/approve",
        json={"approver": "test", "confirm_environment": chosen["confirm_with"]},
    )
    assert approved.status_code == 200, approved.text
    second = brief(client)
    assert chosen["id"] in {p["id"] for p in second["proposals"]}
    assert "approved earlier, not run yet" in second["memo"]["markdown"]
    assert len(open_ones(client)) == len(first["proposals"])


def test_tidy_closes_copies_left_from_before(client) -> None:
    client.post(f"/api/samples/{DEMO_ID}/import")
    mayor = client.app.state.mayor
    first = brief(client)
    for proposal in first["proposals"]:
        row = mayor.repo.get_proposal(proposal["id"])
        values = {**row.model_dump(), "id": proposal["id"] + "_copy"}
        mayor.repo.add_proposal(ProposalRow(**{**values, "created_at": "2026-11-01T00:00:00Z"}))
    assert len(open_ones(client)) == 2 * len(first["proposals"])
    closed = mayor.tidy("test")
    assert sorted(closed) == sorted(p["id"] + "_copy" for p in first["proposals"]), (
        "the newest stays open"
    )
    assert sorted(p["id"] for p in open_ones(client)) == sorted(p["id"] for p in first["proposals"])


def test_a_proposal_turned_down_for_a_run_is_not_proposed_again(client) -> None:
    client.post(f"/api/samples/{DEMO_ID}/import")
    first = brief(client)
    for proposal in first["proposals"]:
        rejected = client.post(
            f"/api/mayor/proposals/{proposal['id']}/reject", json={"approver": "test"}
        )
        assert rejected.status_code == 200, rejected.text
    again = brief(client)
    assert again["proposals"] == []
    for proposal in first["proposals"]:
        assert f"Not proposed again: {proposal['title']} (turned down" in again["memo"]["markdown"]


def test_a_run_going_in_another_process_reports_pooled_progress_only(client) -> None:
    """The official run runs in the CLI; the API shows how far it got, never per version (D-031)."""
    from support.mayor import dev_outcomes, store_run

    run_id = store_run(
        client.app.state.repo,
        run_id="run_20261128-0600_prod_blnd",
        environment="production",
        status="running",
    )
    body = check(client, "GET", "/api/runs/{run_id}", client.get(f"/api/runs/{run_id}"))
    assert body["status"] == "running"
    assert body["counts"]["citizens"] == len(dev_outcomes())
    assert set(body["counts"]) == {
        "citizens",
        "assigned",
        "decided",
        "conversions",
        "errors",
        "excluded",
        "untracked_conversions",
    }, "totals only: nothing per version"


def test_the_mayor_wont_report_a_production_run_that_never_completed(client) -> None:
    from support.mayor import store_run

    for status in ("paused", "stopped"):
        run_id = store_run(
            client.app.state.repo,
            run_id=f"run_20261128-0700_prod_{status[:4]}",
            environment="production",
            status=status,
        )
        refused = client.post(f"/api/mayor/brief/{run_id}", params={"use_llm": "false"})
        assert refused.status_code == 409, refused.text
