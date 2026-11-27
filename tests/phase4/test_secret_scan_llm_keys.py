"""Gate 4 (extra) · the secret scanner knows the failover and fallback LLM key names (D-017).

Fake values are assembled at runtime, so this file never contains a key-shaped string.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCAN = REPO_ROOT / "scripts" / "secret_scan.py"


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def temp_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "Gate Test")
    git(repo, "config", "user.email", "gate-test@example.invalid")
    return repo


def scan(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCAN), "--tree"], cwd=repo, capture_output=True, text=True, timeout=60
    )


@pytest.mark.parametrize("name", ["LLM_API_KEY_2", "LLM_API_KEY_3", "LLM_FALLBACK_API_KEY"])
def test_new_llm_key_names_are_caught(temp_repo: Path, name: str) -> None:
    value = "Vb7Kp2" * 5  # not a known prefix: only the assignment rule can catch it
    (temp_repo / "settings.env").write_text(f"# notes\n{name}={value}\n")
    result = scan(temp_repo)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "settings.env:2" in result.stdout and f"secret_in_{name}" in result.stdout
    assert value not in result.stdout + result.stderr  # printed masked


def test_blank_new_llm_key_names_pass(temp_repo: Path) -> None:
    (temp_repo / "settings.env").write_text(
        "LLM_API_KEY_2=\nLLM_API_KEY_3=   # optional\nLLM_FALLBACK_API_KEY=<your key>\n"
    )
    result = scan(temp_repo)
    assert result.returncode == 0, result.stdout + result.stderr
