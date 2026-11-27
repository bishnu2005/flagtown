"""Gate 0 · scripts/secret_scan.py catches a planted fake key and passes a clean tree (A5).

Fake keys are assembled at runtime, so this file itself never contains a key-shaped string.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCAN = REPO_ROOT / "scripts" / "secret_scan.py"


def fake(prefix: str, body: str, repeat: int) -> str:
    return prefix + body * repeat


FAKE_SECRETS = {
    "flagsmith_server_key": fake("ser.", "Fk9xQz", 4),
    "openai_style_key": fake("sk-" + "proj-", "Ab12Cd34Ef", 4),
    "groq_key": fake("gsk_", "Gq7Rt5Yu", 6),
    "admin_api_header": "Authorization: Api-" + "Key " + fake("AbCd1234.", "Ef56Gh", 5),
    "token_header": "Authorization: To" + "ken " + fake("", "a1b2c3d4", 5),
    "private_key": "-----BEGIN " + "RSA PRIVATE" + " KEY-----",
    "env_assignment": "LLM_API" + "_KEY=" + fake("", "q8Zr", 6),
}


def run_scan(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCAN), *args], cwd=cwd, capture_output=True, text=True, timeout=60
    )


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def temp_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "Gate Test")
    git(repo, "config", "user.email", "gate-test@example.invalid")
    (repo / "README.md").write_text("# temp repo for the secret-scan test\n")
    git(repo, "add", "README.md")
    git(repo, "commit", "-q", "-m", "init")
    return repo


@pytest.mark.parametrize("kind", sorted(FAKE_SECRETS))
def test_scanner_catches_planted_fake_key(temp_repo: Path, kind: str) -> None:
    secret = FAKE_SECRETS[kind]
    target = "settings.env" if kind == "env_assignment" else "settings.txt"
    (temp_repo / target).write_text(f"harmless line\n{secret}\n")
    result = run_scan(temp_repo, "--tree")
    assert result.returncode == 1, result.stdout + result.stderr
    assert f"{target}:2" in result.stdout
    if kind != "private_key":  # findings are printed masked, never in full
        assert secret not in result.stdout + result.stderr


def test_scanner_passes_clean_tree(temp_repo: Path) -> None:
    shutil.copy(REPO_ROOT / ".env.example", temp_repo / ".env.example")
    shutil.copy(REPO_ROOT / "CLAUDE.md", temp_repo / "CLAUDE.md")  # mentions ser., sk-, Api-Key
    (temp_repo / "notes.md").write_text(
        "Server keys look like ser.xxxxx and are shown masked, e.g. ser.ab…f9.\n"
        "Header format: `Authorization: Api-Key <your admin key>`.\n"
        "FLAGSMITH_ADMIN_API_KEY=<what it looks like, e.g. ser.xxxx>\n"
    )
    git(temp_repo, "add", ".")
    git(temp_repo, "commit", "-q", "-m", "docs")
    result = run_scan(temp_repo, "--tree", "--history")
    assert result.returncode == 0, result.stdout + result.stderr


def test_scanner_catches_a_key_left_in_history(temp_repo: Path) -> None:
    leaked = temp_repo / "config.txt"
    leaked.write_text(FAKE_SECRETS["groq_key"] + "\n")
    git(temp_repo, "add", "config.txt")
    git(temp_repo, "commit", "-q", "-m", "oops")
    git(temp_repo, "rm", "-q", "config.txt")
    git(temp_repo, "commit", "-q", "-m", "remove it")
    assert run_scan(temp_repo, "--tree").returncode == 0
    history = run_scan(temp_repo, "--history")
    assert history.returncode == 1
    assert "config.txt" in history.stdout


def test_scanner_blocks_a_staged_env_file(temp_repo: Path) -> None:
    (temp_repo / ".env").write_text("APP_ENV=development\n")
    git(temp_repo, "add", "-f", ".env")
    result = run_scan(temp_repo, "--staged")
    assert result.returncode == 1
    assert ".env" in result.stdout


def test_scanner_catches_a_staged_key(temp_repo: Path) -> None:
    (temp_repo / "app.txt").write_text(FAKE_SECRETS["flagsmith_server_key"] + "\n")
    git(temp_repo, "add", "app.txt")
    assert run_scan(temp_repo, "--staged").returncode == 1


def test_this_repo_tree_and_history_are_clean() -> None:
    result = run_scan(REPO_ROOT, "--tree", "--history")
    assert result.returncode == 0, result.stdout + result.stderr


def test_pre_commit_hook_runs_the_scanner() -> None:
    hooks_path = subprocess.run(
        ["git", "config", "core.hooksPath"], cwd=REPO_ROOT, capture_output=True, text=True
    ).stdout.strip()
    assert hooks_path == "scripts/hooks", "run `make setup` to install the pre-commit hook"
    hook = REPO_ROOT / "scripts" / "hooks" / "pre-commit"
    assert hook.stat().st_mode & stat.S_IXUSR, "hook must be executable"
    assert "secret_scan.py --staged" in hook.read_text()
    assert os.access(SCAN, os.R_OK)
