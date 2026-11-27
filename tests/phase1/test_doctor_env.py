"""Gate 1 (extra) · `flagtown doctor --env development` fails clearly when setup is missing.

The real all-✅ run is a live gate command (gates.yaml). Offline, with no keys, it must exit 1,
name the manual task that fixes each gap, and never reach the network.
"""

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


def env_file(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    path.write_text(ENV_EXAMPLE.read_text().replace("API_PORT=8000", f"API_PORT={free_port()}", 1))
    return path


def test_doctor_env_without_keys_fails_and_names_the_tasks(
    clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result = CliRunner().invoke(
        app,
        ["doctor", "--env", "development"],
        env={"FLAGTOWN_ENV_FILE": str(env_file(tmp_path)), "COLUMNS": "200"},
    )
    assert result.exit_code == 1, result.output
    for task in ("MT-04", "MT-05", "MT-11"):
        assert task in result.output
    assert "Traceback" not in result.output


def test_doctor_rejects_an_unknown_environment(
    clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result = CliRunner().invoke(
        app,
        ["doctor", "--env", "staging"],
        env={"FLAGTOWN_ENV_FILE": str(env_file(tmp_path)), "COLUMNS": "200"},
    )
    assert result.exit_code == 2
    assert "staging" in result.output
