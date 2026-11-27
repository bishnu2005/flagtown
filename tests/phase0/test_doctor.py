"""Gate 0 (extra) · `flagtown doctor --offline` checks config, keys and tools, and masks keys."""

from __future__ import annotations

import socket
from pathlib import Path

import pytest
from typer.testing import CliRunner

from flagtown.cli import app

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_doctor_offline_passes_and_masks_keys(
    clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_key = "ser." + "Wd3Kt9" * 4
    env_file = tmp_path / ".env"
    env_file.write_text(
        ENV_EXAMPLE.read_text()
        .replace("API_PORT=8000", f"API_PORT={free_port()}", 1)
        .replace("FLAGSMITH_ENV_KEY_DEVELOPMENT=", f"FLAGSMITH_ENV_KEY_DEVELOPMENT={fake_key}", 1)
    )
    result = CliRunner().invoke(
        app, ["doctor", "--offline"], env={"FLAGTOWN_ENV_FILE": str(env_file), "COLUMNS": "160"}
    )
    assert result.exit_code == 0, result.output
    assert fake_key not in result.output
    assert "ser.Wd…t9" in result.output


def test_doctor_explains_a_broken_config(clean_env: pytest.MonkeyPatch, tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app,
        ["doctor", "--offline"],
        env={"FLAGTOWN_ENV_FILE": str(tmp_path / "missing.env"), "COLUMNS": "160"},
    )
    assert result.exit_code == 1
    assert "DATABASE_URL" in result.output
