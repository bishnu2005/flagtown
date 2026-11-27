"""Phase 5 fixtures: an app wired to FakeGateways (no network), plus helpers to finish runs."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from flagtown.config import Settings, load_settings
from flagtown.flags.fake_gateway import FakeGateway
from flagtown.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"


@pytest.fixture
def settings_factory(clean_env: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., Settings]:
    def make(**overrides: str) -> Settings:
        values = {
            "RUNS_DIR": str(tmp_path / "runs"),
            "DATABASE_URL": f"sqlite:///{tmp_path / 'flagtown.db'}",
            "SIM_SPAWN_INTERVAL_MS": "5",
            **overrides,
        }
        lines = []
        for line in ENV_EXAMPLE.read_text().splitlines():
            key = line.split("=", 1)[0]
            lines.append(f"{key}={values[key]}" if key in values else line)
        path = tmp_path / ".env"
        path.write_text("\n".join(lines) + "\n")
        return load_settings(env_file=path)

    return make


@pytest.fixture
def settings(settings_factory: Callable[..., Settings]) -> Settings:
    return settings_factory()


@pytest.fixture
def fakes() -> dict[str, FakeGateway]:
    """The registry's gateways (stall + world endpoints), one FakeGateway per environment."""
    return {}


@pytest.fixture
def make_client(
    fakes: dict[str, FakeGateway],
) -> Iterator[Callable[[Settings], TestClient]]:
    clients: list[TestClient] = []

    def factory(env: str, _settings: Settings) -> FakeGateway:
        fakes.setdefault(env, FakeGateway(env))
        return fakes[env]

    def make(settings: Settings) -> TestClient:
        client = TestClient(create_app(settings, gateway_factory=factory))
        client.__enter__()  # runs the lifespan (startup: citizens upserted)
        clients.append(client)
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client: Callable[[Settings], TestClient], settings: Settings) -> TestClient:
    return make_client(settings)
