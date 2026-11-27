"""Phase 4 fixtures: settings that point the LLM at a respx-mocked endpoint (no tokens spent)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from support.llm import FAKE_KEY, GOOD, LLM_URL

from flagtown.config import Settings, load_settings

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"


@pytest.fixture
def settings_factory(clean_env: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., Settings]:
    def make(**overrides: str) -> Settings:
        values = {
            "RUNS_DIR": str(tmp_path / "runs"),
            "DATABASE_URL": f"sqlite:///{tmp_path / 'flagtown.db'}",
            "SIM_SPAWN_INTERVAL_MS": "1",
            "LLM_BASE_URL": LLM_URL,
            "LLM_API_KEY": FAKE_KEY,
            "LLM_MODEL": "test-model",
            "LLM_MAX_RPM": "1000",
            "LLM_MAX_TPM": "1000000",
            "LLM_CONCURRENCY": "6",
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
def good_reply() -> dict[str, Any]:
    return dict(GOOD)
