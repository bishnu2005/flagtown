"""Gate 5 · every endpoint has a contract test (B13).

Each case checks the response against the route's own response model and the error paths
against the B13 envelope (`{"error": {"code", "message"}}`). `ROUTES_BY_PHASE` lists every
route the app may have. The first test fails if a route exists without a contract entry, or
if a route up to Phase 5 has no case here.
"""

from __future__ import annotations

import copy
import hashlib
import json

import pytest
from support.api import (
    ROUTES_BY_PHASE,
    app_routes,
    check,
    check_error,
    finished_mock_run,
    wait_for_status,
)
from support.stats_fixture import FIXTURE, A, C, block

from flagtown.flags.fake_gateway import Conversion
from flagtown.flags.gateway import DEFAULT_BANNER_TEXT
from flagtown.personas.generator import load_personas
from flagtown.sim.segments import segments_for
from flagtown.sim.stats import compute_stats
from flagtown.store.models import RunRow

COVERED: set[tuple[str, str]] = set()
NO_RUN = "run_20261127-0000_dev_zzzz"
HUMAN = "ft-human-0123456789ab"
PEOPLE = load_personas()


def covers(*routes: tuple[str, str]):
    def mark(fn):
        COVERED.update(routes)
        return fn

    return mark


def test_every_route_is_listed_and_every_route_up_to_phase_5_is_covered(client) -> None:
    listed = set().union(*ROUTES_BY_PHASE.values())
    routes = app_routes(client.app)
    assert routes <= listed, f"routes with no contract entry: {sorted(routes - listed)}"
    due = set().union(*(r for phase, r in ROUTES_BY_PHASE.items() if phase <= 5))
    assert due <= routes, f"listed but missing from the app: {sorted(due - routes)}"
    assert due <= COVERED, f"no contract case for: {sorted(due - COVERED)}"


# ---------------------------------------------------------------------- app info


@covers(("GET", "/api/health"))
def test_health(client) -> None:
    body = check(client, "GET", "/api/health", client.get("/api/health"))
    assert body["status"] == "ok"
    assert set(body["flagsmith"]) == {"development", "production", "calibration"}


@covers(("GET", "/api/config"))
def test_config(client) -> None:
    body = check(client, "GET", "/api/config", client.get("/api/config"))
    assert body["environments"] == ["development", "production", "calibration"]
    experiment = body["experiment"]
    assert experiment["name"] == "Combo-first menu"
    assert "Chai + Samosa ₹30" in experiment["hypothesis"]
    assert experiment["flag"] == "stall_menu_layout"
    assert experiment["metric_event"] == "add_to_cart"
    assert [(v["value"], v["flagsmith_key"], v["role"]) for v in experiment["variants"]] == [
        ("a_la_carte", "control", "control"),
        ("combo_first", "combo_first", "treatment"),
    ]
    assert body["flags"] == {
        "experiment": "stall_menu_layout",
        "festival_banner": "stall_festival_banner",
        "menu_language": "stall_menu_language",
    }
    assert body["segments"] == ["budget_students", "slow_network", "hindi_readers"]
    assert body["prompt"]["version"] == "citizen-v1"
    assert len(body["prompt"]["sha256"]) == 64 and len(body["prompt"]["render_sha256"]) == 64
    assert body["population"]["default_size"] == 400 and len(body["population"]["sha256"]) == 64


# ---------------------------------------------------------------------- citizens


@covers(("GET", "/api/citizens"))
def test_citizens_page_and_segment_filter(client) -> None:
    body = check(client, "GET", "/api/citizens", client.get("/api/citizens"))
    assert (body["total"], body["limit"], body["offset"]) == (400, 50, 0)
    assert len(body["citizens"]) == 50
    first = body["citizens"][0]
    assert first["citizen_id"] == "c0001"
    assert set(first["segments"]) == segments_for(PEOPLE[0].traits.model_dump())
    page = check(client, "GET", "/api/citizens", client.get("/api/citizens?limit=5&offset=10"))
    assert [c["citizen_id"] for c in page["citizens"]] == [f"c{i:04d}" for i in range(11, 16)]

    expected = [
        p.citizen_id for p in PEOPLE if "budget_students" in segments_for(p.traits.model_dump())
    ]
    seg = check(
        client,
        "GET",
        "/api/citizens",
        client.get("/api/citizens?segment=budget_students&limit=400"),
    )
    assert seg["total"] == len(expected) and seg["segment"] == "budget_students"
    assert [c["citizen_id"] for c in seg["citizens"]] == expected

    check_error(client.get("/api/citizens?segment=rich_people"), 400, "bad_request")
    check_error(client.get("/api/citizens?limit=0"), 422, "validation_error")
    check_error(client.get("/api/citizens?limit=401"), 422, "validation_error")
    check_error(client.get("/api/citizens?offset=-1"), 422, "validation_error")


@covers(("GET", "/api/citizens/{citizen_id}"))
def test_citizen_detail_lists_decisions_across_runs(client) -> None:
    first = finished_mock_run(client, 3)
    second = finished_mock_run(client, 3)
    body = check(client, "GET", "/api/citizens/{citizen_id}", client.get("/api/citizens/c0002"))
    assert body["citizen_id"] == "c0002" and body["name"] == PEOPLE[1].name
    assert body["traits"]["budget_inr"] == PEOPLE[1].traits.budget_inr
    assert {d["run_id"] for d in body["decisions"]} == {first, second}
    assert all(d["environment"] == "development" for d in body["decisions"])
    check_error(client.get("/api/citizens/c9999"), 404, "citizen_not_found")


# ---------------------------------------------------------------------- runs


@covers(("POST", "/api/runs"))
def test_start_run(client) -> None:
    started = client.post(
        "/api/runs", json={"environment": "development", "population_size": 2, "mode": "mock"}
    )
    body = check(client, "POST", "/api/runs", started, 201)
    assert body["status"] == "running"
    wait_for_status(client, body["run_id"])
    bad_env = {"environment": "staging", "population_size": 2, "mode": "mock"}
    check_error(client.post("/api/runs", json=bad_env), 422, "validation_error")
    too_big = {"environment": "development", "population_size": 401, "mode": "mock"}
    check_error(client.post("/api/runs", json=too_big), 422, "validation_error")
    mock_prod = {"environment": "production", "population_size": 2, "mode": "mock"}
    check_error(client.post("/api/runs", json=mock_prod), 403, "integrity_error")


@covers(("GET", "/api/runs"), ("GET", "/api/runs/{run_id}"))
def test_list_and_get_run(client) -> None:
    run_id = finished_mock_run(client, 3)
    listed = check(client, "GET", "/api/runs", client.get("/api/runs"))
    assert listed[0]["run_id"] == run_id
    one = check(client, "GET", "/api/runs/{run_id}", client.get(f"/api/runs/{run_id}"))
    assert one["status"] == "completed" and one["counts"]["citizens"] == 3
    check_error(client.get(f"/api/runs/{NO_RUN}"), 404, "run_not_found")


@covers(("POST", "/api/runs/{run_id}/stop"))
def test_stop_run(settings_factory, make_client) -> None:
    client = make_client(settings_factory(SIM_SPAWN_INTERVAL_MS="150"))
    run_id = client.post(
        "/api/runs", json={"environment": "development", "population_size": 30, "mode": "mock"}
    ).json()["run_id"]
    body = check(
        client, "POST", "/api/runs/{run_id}/stop", client.post(f"/api/runs/{run_id}/stop"), 202
    )
    assert body["status"] == "stopping"
    wait_for_status(client, run_id, ("stopped",))
    check_error(client.post(f"/api/runs/{run_id}/stop"), 409, "run_conflict")
    check_error(client.post(f"/api/runs/{NO_RUN}/stop"), 404, "run_not_found")


@covers(("GET", "/api/runs/{run_id}/stats"))
def test_run_stats(client) -> None:
    run_id = finished_mock_run(client, 12)
    body = check(client, "GET", "/api/runs/{run_id}/stats", client.get(f"/api/runs/{run_id}/stats"))
    assert body["run_id"] == run_id and body["label"] == "local mirror"
    assert body["segment"] == "all" and body["flagsmith_result"] is None
    manager = client.app.state.runs
    budgets = {p.citizen_id: p.traits.budget_inr for p in manager.people}
    expected = compute_stats(manager.repo.outcomes(run_id), budgets=budgets)
    for key in ("totals", "variants", "segments", "top_reasons", "guardrail", "quality"):
        assert body[key] == expected[key], key
    seg = check(
        client,
        "GET",
        "/api/runs/{run_id}/stats",
        client.get(f"/api/runs/{run_id}/stats?segment=hindi_readers"),
    )
    assert seg["segment"] == "hindi_readers"
    check_error(client.get(f"/api/runs/{run_id}/stats?segment=nope"), 400, "bad_request")
    check_error(client.get(f"/api/runs/{NO_RUN}/stats"), 404, "run_not_found")


def _stored_fixture_run(client, run_id: str = "run_20261127-0000_dev_fxtr") -> str:
    repo = client.app.state.runs.repo
    repo.create_run(
        RunRow(
            run_id=run_id,
            environment="development",
            mode="mock",
            scenario="kulhad_corner",
            status="completed",
            population_size=len(FIXTURE),
            persona_sha256="0" * 64,
            git_sha="test",
            created_at="2026-11-27T00:00:00.000000Z",
        )
    )
    for outcome in FIXTURE:
        repo.add_outcome(run_id, copy.deepcopy(outcome))
    return run_id


@covers(("GET", "/api/runs/{run_id}/stats"))
def test_run_stats_api_matches_the_hand_computed_fixture(client) -> None:
    run_id = _stored_fixture_run(client)
    body = check(client, "GET", "/api/runs/{run_id}/stats", client.get(f"/api/runs/{run_id}/stats"))
    assert body["variants"] == {A: block(4, 2, 0.5, 25.0, 1), C: block(5, 3, 0.6, 33.33, 1)}
    assert body["totals"]["untracked_conversions"] == 1
    assert body["guardrail"] == {"felt_pushy_rate": {A: 0.0, C: 0.5}}


@covers(("GET", "/api/runs/{run_id}/decisions"))
def test_decisions_page_and_filters(client) -> None:
    run_id = finished_mock_run(client, 12)
    path = "/api/runs/{run_id}/decisions"
    body = check(client, "GET", path, client.get(f"/api/runs/{run_id}/decisions"))
    assert body["run_id"] == run_id and body["total"] == 12 and len(body["decisions"]) == 12
    assert "snapshot_text" not in body["decisions"][0]  # summaries; the detail has the snapshot
    ids = [d["citizen_id"] for d in body["decisions"]]

    def listed(query: str) -> list[dict]:
        return check(client, "GET", path, client.get(f"/api/runs/{run_id}/decisions?{query}"))[
            "decisions"
        ]

    combo = listed("variant=combo_first")
    assert combo and all(d["variant"] == "combo_first" for d in combo)
    added = listed("decision=add_to_cart")
    assert all(d["decision"] == "add_to_cart" for d in added)
    left = listed("decision=leave")
    assert len(added) + len(left) == sum(d["status"] == "decided" for d in body["decisions"])
    slow = listed("segment=slow_network")
    assert all("slow_network" in d["segments"] for d in slow)
    page = check(client, "GET", path, client.get(f"/api/runs/{run_id}/decisions?limit=5&offset=5"))
    assert page["total"] == 12 and [d["citizen_id"] for d in page["decisions"]] == ids[5:10]
    for query in ("variant=fancy", "decision=maybe", "segment=nope"):
        check_error(client.get(f"/api/runs/{run_id}/decisions?{query}"), 400, "bad_request")
    check_error(client.get(f"/api/runs/{run_id}/decisions?limit=0"), 422, "validation_error")
    check_error(client.get(f"/api/runs/{NO_RUN}/decisions"), 404, "run_not_found")


@covers(("GET", "/api/runs/{run_id}/decisions/{citizen_id}"))
def test_decision_detail_has_the_snapshot_and_menu(client) -> None:
    run_id = finished_mock_run(client, 4)
    path = "/api/runs/{run_id}/decisions/{citizen_id}"
    body = check(client, "GET", path, client.get(f"/api/runs/{run_id}/decisions/c0001"))
    assert body["citizen_id"] == "c0001" and body["run_id"] == run_id
    assert body["snapshot_text"]
    digest = hashlib.sha256(body["snapshot_text"].encode("utf-8")).hexdigest()
    assert digest == body["snapshot_sha256"]
    assert body["menu"]["variant"] == body["variant"]
    assert body["menu"]["language"] == body["language"]
    check_error(client.get(f"/api/runs/{run_id}/decisions/c0399"), 404, "decision_not_found")
    check_error(client.get(f"/api/runs/{NO_RUN}/decisions/c0001"), 404, "run_not_found")


GOOD_RESULT = {
    "source": "entered_from_dashboard",
    "experiment_id": 1447,
    "entered_by": "gate-test",
    "variants": {
        "a_la_carte": {
            "exposures": 200,
            "conversions": 90,
            "conversion_rate": 0.45,
            "credible_interval": [0.38, 0.52],
        },
        "combo_first": {
            "exposures": 200,
            "conversions": 110,
            "conversion_rate": 0.55,
            "credible_interval": [0.48, 0.62],
        },
    },
    "win_probability": {"combo_first": 0.92},
    "notes": "typed in from the dashboard",
}


@covers(("POST", "/api/runs/{run_id}/flagsmith-result"))
def test_record_flagsmith_result(client) -> None:
    run_id = finished_mock_run(client, 2)
    path = "/api/runs/{run_id}/flagsmith-result"
    url = f"/api/runs/{run_id}/flagsmith-result"
    body = check(client, "POST", path, client.post(url, json=GOOD_RESULT), 201)
    assert body["run_id"] == run_id and body["source"] == "entered_from_dashboard"
    assert body["experiment_id"] == 1447
    assert body["result"]["variants"]["combo_first"]["conversions"] == 110
    stats = client.get(f"/api/runs/{run_id}/stats").json()
    assert stats["flagsmith_result"]["id"] == body["id"]

    def broken(change) -> dict:
        payload = json.loads(json.dumps(GOOD_RESULT))
        change(payload)
        return payload

    for change in (
        lambda p: p["variants"]["a_la_carte"].update(conversions=500),  # more than exposures
        lambda p: p["variants"].update(dessert_first=p["variants"]["a_la_carte"]),
        lambda p: p.update(win_probability={"combo_first": 1.5}),
        lambda p: p["variants"]["combo_first"].update(credible_interval=[0.6, 0.4]),
        lambda p: p.update(source="made_up"),
        lambda p: p.update(variants={}),
    ):
        check_error(client.post(url, json=broken(change)), 422, "validation_error")
    check_error(client.post(f"/api/runs/{NO_RUN}/flagsmith-result", json=GOOD_RESULT), 404)


# ---------------------------------------------------------------------- world and stall


@covers(("GET", "/api/world"))
def test_world(client) -> None:
    body = check(client, "GET", "/api/world", client.get("/api/world?environment=development"))
    assert body["environment"] == "development"
    assert body["festival_banner"] == {"enabled": False, "text": DEFAULT_BANNER_TEXT}
    assert body["menu_language_default"] == "en" and body["updated_at"].endswith("Z")
    check_error(client.get("/api/world?environment=staging"), 422, "validation_error")


@covers(("GET", "/api/stall/menu"))
def test_stall_menu_records_the_exposure(client, fakes) -> None:
    path = "/api/stall/menu"
    body = check(
        client, "GET", path, client.get(f"{path}?identifier={HUMAN}&environment=development")
    )
    fake = fakes["development"]
    assert body["variant"] == fake.bucket(HUMAN) and body["in_experiment"] is True
    assert fake.exposures[HUMAN] in ("control", "combo_first")  # recorded on render
    assert body["identifier"] == HUMAN and body["environment"] == "development"
    assert body["sections"] and all(section["items"] for section in body["sections"])
    calibrated = check(
        client, "GET", path, client.get(f"{path}?identifier={HUMAN}&environment=calibration")
    )
    assert calibrated["environment"] == "calibration"
    assert fakes["calibration"].traits[HUMAN]["population"] == "human"

    refused = [
        (f"{path}?identifier={HUMAN}&environment=production", 403, "integrity_error"),
        (f"{path}?identifier=ft-cal-abcd-c0001&environment=calibration", 403, "integrity_error"),
        (f"{path}?identifier=bad%20id!&environment=development", 422, "validation_error"),
        (f"{path}?identifier={HUMAN}&environment=staging", 422, "validation_error"),
    ]
    for url, status, code in refused:
        check_error(client.get(url), status, code)
    assert "production" not in fakes  # nothing was even read from Production


@covers(("POST", "/api/stall/cart"))
def test_stall_cart_tracks_the_server_side_value(client, fakes) -> None:
    path = "/api/stall/cart"
    client.get(f"/api/stall/menu?identifier={HUMAN}&environment=development")
    cart = {"identifier": HUMAN, "environment": "development", "items": ["masala_chai", "samosa"]}
    body = check(client, "POST", path, client.post(path, json=cart))
    assert body == {"cart_value_inr": 35, "tracked": True}  # 20 + 15, from the catalog
    fake = fakes["development"]
    assert fake.counted_conversions[-1] == Conversion(HUMAN, "add_to_cart", 35)

    fresh = "ft-human-ffffffffffff"  # no menu first: the exposure is recorded before the event
    body = check(
        client,
        "POST",
        path,
        client.post(path, json={**cart, "identifier": fresh, "items": ["poha"]}),
    )
    assert body == {"cart_value_inr": 30, "tracked": True}
    assert fresh in fake.exposures and fake.counted_conversions[-1].identifier == fresh

    check_error(client.post(path, json={**cart, "items": ["caviar"]}), 422, "unknown_items")
    check_error(client.post(path, json={**cart, "items": []}), 422, "validation_error")
    check_error(
        client.post(path, json={**cart, "environment": "production"}), 403, "integrity_error"
    )
    synthetic = {**cart, "environment": "calibration", "identifier": "ft-cal-abcd-c0001"}
    check_error(client.post(path, json=synthetic), 403, "integrity_error")


@covers(("WS", "/ws/runs/{run_id}"))
def test_ws_envelope(client) -> None:
    run_id = finished_mock_run(client, 2)
    with client.websocket_connect(f"/ws/runs/{run_id}") as ws:
        snapshot = ws.receive_json()
    assert set(snapshot) == {"seq", "type", "run_id", "ts", "citizen_id", "data"}
    assert snapshot["type"] == "snapshot" and snapshot["run_id"] == run_id
    assert snapshot["data"]["stats"]["quality"]["over_budget_carts"].keys() == {A, C}


@pytest.mark.parametrize(
    "url",
    ["/api/nope", "/api/runs/run_x/decisions/c0001/extra"],
)
def test_unknown_paths_use_the_envelope(client, url: str) -> None:
    check_error(client.get(url), 404, "not_found")
