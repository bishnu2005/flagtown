"""Gate 3 · the mock LLM can never touch Production or Calibration (A6, B11)."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from flagtown.agents.mock import MockDecider
from flagtown.core.errors import IntegrityError
from flagtown.main import create_app
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo


@pytest.mark.parametrize("environment", ["production", "calibration"])
def test_mock_decider_refuses_production_and_calibration(environment: str) -> None:
    with pytest.raises(IntegrityError):
        MockDecider(environment)


def test_mock_decider_is_allowed_in_development() -> None:
    assert MockDecider("development").model == "mock-v1"


@pytest.mark.parametrize("environment", ["production", "calibration"])
def test_run_manager_refuses_a_mock_run_outside_development(settings, environment: str) -> None:
    manager = RunManager(settings, repo=Repo(make_engine(settings.database_url)))
    with pytest.raises(IntegrityError):
        asyncio.run(manager.start(environment, 5, "mock"))
    assert manager.repo.list_runs() == []  # nothing was created


def test_api_answers_a_mock_production_run_with_403(settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.post(
            "/api/runs", json={"environment": "production", "population_size": 5, "mode": "mock"}
        )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "integrity_error"
