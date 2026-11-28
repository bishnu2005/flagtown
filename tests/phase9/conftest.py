"""Phase 9 fixtures: settings with a temp DB and runs dir, and an app wired to FakeGateways."""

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
            "SIM_SPAWN_INTERVAL_MS": "2",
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
def make_client(settings: Settings) -> Callable[..., TestClient]:
    def make(**kwargs: object) -> TestClient:
        fakes: dict[str, FakeGateway] = {}

        def factory(env: str, _settings: Settings) -> FakeGateway:
            fakes.setdefault(env, FakeGateway(env))
            return fakes[env]

        return TestClient(create_app(settings, gateway_factory=factory, **kwargs))

    return make


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> Iterator[TestClient]:
    with make_client(frontend_dir=None) as test_client:
        yield test_client
