"""Phase 3 fixtures: settings pointing at a temp DB and runs dir, plus a run-to-the-end helper."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from flagtown.config import Settings, load_settings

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
