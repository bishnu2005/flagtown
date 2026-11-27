"""Phase 6 fixtures: an app with FakeGateways, a respx-mockable LLM, and a Mayor whose CLI and
environment-key lookups are fakes (no network, no Flagsmith writes)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from support.llm import FAKE_KEY, LLM_URL
from support.mayor import FakeCli

from flagtown.config import Settings, load_settings
from flagtown.flags.fake_gateway import FakeGateway
from flagtown.main import create_app
from flagtown.mayor.service import MayorService

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"


@pytest.fixture
def settings_factory(clean_env: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., Settings]:
    def make(**overrides: str) -> Settings:
        values = {
            "RUNS_DIR": str(tmp_path / "runs"),
            "DATABASE_URL": f"sqlite:///{tmp_path / 'flagtown.db'}",
            "SIM_SPAWN_INTERVAL_MS": "5",
            "LLM_BASE_URL": LLM_URL,
            "LLM_API_KEY": FAKE_KEY,
            "LLM_MODEL": "test-model",
            "LLM_MAX_RPM": "1000",
            "LLM_MAX_TPM": "1000000",
            "FLAGSMITH_PROJECT_ID": "56798",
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
def fake_cli() -> FakeCli:
    return FakeCli()


@pytest.fixture
def make_client(fake_cli: FakeCli) -> Iterator[Callable[[Settings], TestClient]]:
    clients: list[TestClient] = []
    fakes: dict[str, FakeGateway] = {}

    def factory(env: str, _settings: Settings) -> FakeGateway:
        fakes.setdefault(env, FakeGateway(env))
        return fakes[env]

    def make(settings: Settings) -> TestClient:
        app = create_app(settings, gateway_factory=factory)
        runs = app.state.runs
        app.state.mayor = MayorService(
            settings,
            app.state.repo,
            runs,
            runs.llm,
            cli=fake_cli,
            env_key=lambda env: f"KEY{env.upper()}",
        )
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client: Callable[[Settings], TestClient], settings: Settings) -> TestClient:
    return make_client(settings)
