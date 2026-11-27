"""Gate 0 · GET /api/health returns 200 with every B13 field; errors use the B13 envelope."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import flagtown
from flagtown.config import load_settings
from flagtown.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"


@pytest.fixture
def client(clean_env: pytest.MonkeyPatch) -> Iterator[TestClient]:
    with TestClient(create_app(load_settings(env_file=ENV_EXAMPLE))) as test_client:
        yield test_client


def test_health_returns_200_with_all_fields(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "version", "git_sha", "flagsmith", "llm"}
    assert body["status"] == "ok"
    assert body["version"] == flagtown.__version__
    assert isinstance(body["git_sha"], str) and body["git_sha"]
    assert set(body["flagsmith"]) == {"development", "production", "calibration"}
    assert set(body["flagsmith"].values()) == {"not_configured"}  # .env.example ships no keys
    assert body["llm"] == {"provider": "groq", "model": None, "configured": False}


def test_health_reports_configured_keys_without_leaking_them(
    clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_key = "ser." + "Hc4Yp8" * 4
    env_file = tmp_path / ".env"
    env_file.write_text(
        ENV_EXAMPLE.read_text().replace(
            "FLAGSMITH_ENV_KEY_DEVELOPMENT=", f"FLAGSMITH_ENV_KEY_DEVELOPMENT={fake_key}", 1
        )
    )
    with TestClient(create_app(load_settings(env_file=env_file))) as test_client:
        response = test_client.get("/api/health")
    assert response.json()["flagsmith"] == {
        "development": "configured",
        "production": "not_configured",
        "calibration": "not_configured",
    }
    assert fake_key not in response.text


def test_errors_use_the_b13_envelope(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found"}}
