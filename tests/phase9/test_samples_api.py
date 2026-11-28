"""The town UI's data: committed real recordings, and the scenario on every run summary.

- `GET /api/samples` lists the committed recordings (B6 `samples/`), read from their own files.
- `POST /api/samples/{run_id}/import` loads one into the database, so its decisions, stats and
  the Mayor work on it. A second import changes nothing.
- Run summaries (REST and the WebSocket snapshot) name their scenario pack, so a UI shows the
  right experiment for any pack, not just the case study.
"""

from __future__ import annotations

import json

from support.api import ROUTES_BY_PHASE, app_routes, check, check_error, wait_for_status

from flagtown.sim.replay import SAMPLES_DIR, committed_samples

COVERED: set[tuple[str, str]] = set()
DEMO = SAMPLES_DIR / "demo-run"
DEMO_META = json.loads((DEMO / "run.json").read_text(encoding="utf-8"))
DEMO_ID = DEMO_META["run_id"]
IMPORT = "/api/samples/{run_id}/import"
DEMO_EVENTS = [
    json.loads(line)
    for line in (DEMO / "events.jsonl").read_text(encoding="utf-8").splitlines()
    if line.strip()
]


def covers(*routes: tuple[str, str]):
    def mark(fn):
        COVERED.update(routes)
        return fn

    return mark


def test_every_phase_9_route_is_in_the_app_and_has_a_contract_case(client) -> None:
    routes = app_routes(client.app)
    assert ROUTES_BY_PHASE[9] <= routes, sorted(ROUTES_BY_PHASE[9] - routes)
    assert routes <= set().union(*ROUTES_BY_PHASE.values()), "a route has no contract entry"
    assert ROUTES_BY_PHASE[9] <= COVERED, sorted(ROUTES_BY_PHASE[9] - COVERED)


@covers(("GET", "/api/samples"))
def test_samples_lists_every_committed_recording_from_its_own_files(client) -> None:
    body = check(client, "GET", "/api/samples", client.get("/api/samples"))
    expected = {meta["run_id"]: (folder, meta) for folder, meta in committed_samples()}
    assert {s["run_id"] for s in body} == set(expected) and DEMO_ID in expected
    for sample in body:
        folder, meta = expected[sample["run_id"]]
        assert sample["folder"] == folder.name
        assert sample["scenario"] == meta["scenario"]
        assert sample["environment"] == meta["environment"]
        assert sample["mode"] == meta["mode"] == "live", "samples are real recordings"
        assert sample["population_size"] == meta["population_size"]
        assert sample["model"] == meta["model"]
        assert sample["totals"] == meta["totals"]
    demo = next(s for s in body if s["run_id"] == DEMO_ID)
    assert demo["events"] == len(DEMO_EVENTS)


@covers(("POST", "/api/samples/{run_id}/import"))
def test_importing_a_sample_makes_its_decisions_stats_and_details_available(client) -> None:
    path = f"/api/samples/{DEMO_ID}/import"
    assert client.get(f"/api/runs/{DEMO_ID}").status_code == 404
    run = check(client, "POST", IMPORT, client.post(path))
    assert run["run_id"] == DEMO_ID and run["scenario"] == DEMO_META["scenario"]
    assert run["status"] == DEMO_META["status"] and run["counts"] == DEMO_META["totals"]

    decided = [e for e in DEMO_EVENTS if e["type"] == "citizen.decided"]
    listing = client.get(f"/api/runs/{DEMO_ID}/decisions", params={"limit": 200}).json()
    assert listing["total"] == len(decided)
    stats = client.get(f"/api/runs/{DEMO_ID}/stats").json()
    variants = stats["variants"]
    assert stats["totals"] == DEMO_META["totals"]
    assigned = [e for e in DEMO_EVENTS if e["type"] == "citizen.assigned"]
    assert sum(v["exposures"] for v in variants.values()) == len(assigned)
    converted = [e for e in decided if e["data"]["decision"] == "add_to_cart"]
    assert sum(v["conversions"] for v in variants.values()) == len(converted)

    first = decided[0]
    detail = client.get(f"/api/runs/{DEMO_ID}/decisions/{first['citizen_id']}").json()
    assert detail["final_thought"] == first["data"]["final_thought"]
    assert detail["snapshot_text"], "the page the citizen read is rebuilt from the recording"


def test_importing_twice_changes_nothing(client) -> None:
    path = f"/api/samples/{DEMO_ID}/import"
    first = check(client, "POST", IMPORT, client.post(path))
    before = client.get(f"/api/runs/{DEMO_ID}/decisions", params={"limit": 200}).json()
    second = check(client, "POST", IMPORT, client.post(path))
    after = client.get(f"/api/runs/{DEMO_ID}/decisions", params={"limit": 200}).json()
    assert first == second and before == after


def test_importing_an_unknown_sample_is_a_404(client) -> None:
    check_error(
        client.post("/api/samples/run_20261127-0000_dev_zzzz/import"), 404, "sample_not_found"
    )


def test_every_run_summary_names_its_scenario_pack(client) -> None:
    response = client.post(
        "/api/runs",
        json={
            "environment": "development",
            "population_size": 6,
            "mode": "mock",
            "scenario": "data_recharge",
        },
    )
    assert response.status_code == 201, response.text
    run_id = response.json()["run_id"]
    finished = wait_for_status(client, run_id)
    assert finished["scenario"] == "data_recharge"
    listed = {r["run_id"]: r for r in client.get("/api/runs").json()}
    assert listed[run_id]["scenario"] == "data_recharge"
    with client.websocket_connect(f"/ws/runs/{run_id}") as ws:
        snapshot = ws.receive_json()
    assert snapshot["type"] == "snapshot"
    assert snapshot["data"]["run"]["scenario"] == "data_recharge"


@covers(("GET", "/api/mayor/memos"))
def test_a_runs_memos_are_listed_newest_first(client) -> None:
    client.post(f"/api/samples/{DEMO_ID}/import")
    assert (
        check(
            client,
            "GET",
            "/api/mayor/memos",
            client.get("/api/mayor/memos", params={"run_id": DEMO_ID}),
        )
        == []
    )
    made = []
    for _ in range(2):
        response = client.post(f"/api/mayor/brief/{DEMO_ID}", params={"use_llm": "false"})
        assert response.status_code == 201, response.text
        made.append(response.json()["memo"]["memo_id"])
    listed = check(
        client,
        "GET",
        "/api/mayor/memos",
        client.get("/api/mayor/memos", params={"run_id": DEMO_ID}),
    )
    assert [m["memo_id"] for m in listed] == list(reversed(made))
    assert all(m["run_id"] == DEMO_ID for m in listed)


def test_a_hindi_readers_page_also_comes_in_english_for_people_reading_it(client) -> None:
    client.post(f"/api/samples/{DEMO_ID}/import")
    assigned = {e["citizen_id"]: e["data"] for e in DEMO_EVENTS if e["type"] == "citizen.assigned"}
    hindi = next(cid for cid, d in assigned.items() if d.get("language") == "hi")
    english = next(cid for cid, d in assigned.items() if d.get("language") == "en")
    detail = client.get(f"/api/runs/{DEMO_ID}/decisions/{hindi}").json()
    assert detail["snapshot_text"] != detail["snapshot_text_english"], (
        "the citizen's own page is kept"
    )
    assert detail["snapshot_text_english"] and not any(
        "ऀ" <= ch <= "ॿ" for ch in detail["snapshot_text_english"]
    ), "no Devanagari in the English rendering"
    assert (
        client.get(f"/api/runs/{DEMO_ID}/decisions/{english}").json()["snapshot_text_english"]
        is None
    )
