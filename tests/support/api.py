"""Helpers for API tests: drive runs to the end, and check responses against the contract (B13)."""

from __future__ import annotations

import time
from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from flagtown.api.docs import app_routes as walk_routes_of

# Every REST route, by the phase that ships it. Each phase's contract test covers its own routes,
# and checks that the app has no route missing from this list (so nothing ships untested).
ROUTES_BY_PHASE: dict[int, set[tuple[str, str]]] = {
    3: {
        ("POST", "/api/runs"),
        ("GET", "/api/runs"),
        ("GET", "/api/runs/{run_id}"),
        ("POST", "/api/runs/{run_id}/stop"),
        ("WS", "/ws/runs/{run_id}"),
    },
    0: {("GET", "/api/health")},
    5: {
        ("GET", "/api/config"),
        ("GET", "/api/citizens"),
        ("GET", "/api/citizens/{citizen_id}"),
        ("GET", "/api/runs/{run_id}/stats"),
        ("GET", "/api/runs/{run_id}/decisions"),
        ("GET", "/api/runs/{run_id}/decisions/{citizen_id}"),
        ("POST", "/api/runs/{run_id}/flagsmith-result"),
        ("GET", "/api/world"),
        ("GET", "/api/stall/menu"),
        ("POST", "/api/stall/cart"),
    },
    6: {
        ("POST", "/api/mayor/brief/{run_id}"),
        ("GET", "/api/mayor/memos/{memo_id}"),
        ("GET", "/api/mayor/proposals"),
        ("POST", "/api/mayor/proposals/{proposal_id}/approve"),
        ("POST", "/api/mayor/proposals/{proposal_id}/reject"),
        ("POST", "/api/mayor/proposals/{proposal_id}/execute"),
        ("GET", "/api/audit"),
    },
    7: {("GET", "/api/scenarios")},
    8: {("GET", "/stall")},
    9: {
        ("GET", "/api/samples"),
        ("POST", "/api/samples/{run_id}/import"),
        ("GET", "/api/mayor/memos"),
    },
}


def app_routes(app: FastAPI) -> set[tuple[str, str]]:
    return {(method, path) for method, path, _ in walk_routes_of(app)}


def response_model(app: FastAPI, method: str, path: str) -> Any:
    for m, p, route in walk_routes_of(app):
        if (m, p) == (method, path) and isinstance(route, APIRoute):
            return route.response_model
    raise AssertionError(f"no route {method} {path}")


def check(client: TestClient, method: str, path: str, response: Any, status: int = 200) -> Any:
    """The response has the expected status and validates against the route's response model."""
    assert response.status_code == status, (
        f"{method} {path}: {response.status_code} {response.text}"
    )
    model = response_model(client.app, method, path)
    assert model is not None, f"{method} {path} declares no response model"
    body = response.json()
    TypeAdapter(model).validate_python(body)
    return body


def check_error(response: Any, status: int, code: str | None = None) -> dict[str, Any]:
    """B13 error envelope: exactly {"error": {"code", "message"}}."""
    assert response.status_code == status, f"{response.status_code} {response.text}"
    body = response.json()
    assert set(body) == {"error"}, body
    assert set(body["error"]) == {"code", "message"}, body
    assert body["error"]["message"], body
    if code is not None:
        assert body["error"]["code"] == code, body
    return body["error"]


def wait_for_status(
    client: TestClient, run_id: str, done: tuple[str, ...] = ("completed",), timeout: float = 30
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        body = client.get(f"/api/runs/{run_id}").json()
        if body["status"] in done:
            return body
        assert time.monotonic() < deadline, f"{run_id} stuck at {body['status']}"
        time.sleep(0.05)


def finished_mock_run(client: TestClient, size: int = 12) -> str:
    response = client.post(
        "/api/runs", json={"environment": "development", "population_size": size, "mode": "mock"}
    )
    assert response.status_code == 201, response.text
    run_id = response.json()["run_id"]
    wait_for_status(client, run_id)
    return run_id
