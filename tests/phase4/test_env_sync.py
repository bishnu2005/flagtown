"""Gate 4 (extra) · scripts/sync_env.py adds new settings to an existing .env, never touching values."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SYNC = REPO_ROOT / "scripts" / "sync_env.py"


def run(example: Path, env: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SYNC), "--example", str(example), "--env", str(env)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_missing_keys_are_appended_and_existing_values_kept(tmp_path: Path) -> None:
    example = tmp_path / ".env.example"
    example.write_text("A=1\nSECRET=\nNEW_SETTING=42           # a comment\n")
    env = tmp_path / ".env"
    secret = "gsk_" + "Qm3" * 8
    env.write_text(f"A=7\nSECRET={secret}\n")
    result = run(example, env)
    assert result.returncode == 0, result.stderr
    text = env.read_text()
    assert "A=7\n" in text and f"SECRET={secret}\n" in text
    assert "NEW_SETTING=42" in text
    assert secret not in result.stdout + result.stderr  # never prints values
    assert "NEW_SETTING" in result.stdout


def test_sync_is_idempotent(tmp_path: Path) -> None:
    example = tmp_path / ".env.example"
    example.write_text("A=1\nB=2\n")
    env = tmp_path / ".env"
    env.write_text("A=1\n")
    run(example, env)
    once = env.read_text()
    run(example, env)
    assert env.read_text() == once


def test_this_repo_env_example_keys_are_all_settings() -> None:
    from dotenv import dotenv_values

    from flagtown.config import Settings

    assert set(dotenv_values(REPO_ROOT / ".env.example")) == {
        n.upper() for n in Settings.model_fields
    }
