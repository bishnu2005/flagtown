"""Gate 1 (extra) · one gateway per environment, reused; app shutdown flushes and closes them (B8)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from flagtown.config import Settings, load_settings
from flagtown.flags.fake_gateway import FakeGateway
from flagtown.flags.gateway import GatewayRegistry
from flagtown.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"


@pytest.fixture
def settings(clean_env: pytest.MonkeyPatch) -> Settings:
    return load_settings(env_file=ENV_EXAMPLE)


def fake_factory(environment: str, _settings: Settings) -> FakeGateway:
    return FakeGateway(environment)


def test_one_client_per_environment_is_reused(settings: Settings) -> None:
    registry = GatewayRegistry(settings, factory=fake_factory)
    dev = registry.get("development")
    assert registry.get("development") is dev
    assert registry.get("calibration") is not dev


def test_app_shutdown_flushes_then_closes_every_gateway(settings: Settings) -> None:
    app = create_app(settings, gateway_factory=fake_factory)
    with TestClient(app):
        dev = app.state.gateways.get("development")
        cal = app.state.gateways.get("calibration")
    for gateway in (dev, cal):
        names = [call.name for call in gateway.calls]
        assert names[-2:] == ["flush", "close"], names
        assert gateway.closed
