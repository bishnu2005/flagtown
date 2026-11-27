"""Gate 0 · `.env` and runtime files are git-ignored; the B6 layout and MIT license exist."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def check_ignore(path: str) -> int:
    return subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", path], cwd=REPO_ROOT
    ).returncode


def test_env_file_is_git_ignored() -> None:
    result = subprocess.run(["git", "check-ignore", ".env"], cwd=REPO_ROOT, capture_output=True)
    assert result.returncode == 0


@pytest.mark.parametrize(
    "path",
    [
        ".env.local",
        "runs/run_20261128-1200_dev_ABCD/events.jsonl",
        "data/flagtown.db",
        "data/flagtown.db-journal",
        ".gate_state/phase-0.json",
    ],
)
def test_runtime_and_secret_files_are_git_ignored(path: str) -> None:
    assert check_ignore(path) == 0, f"{path} should be git-ignored"


@pytest.mark.parametrize(
    "path",
    [
        ".env.example",
        "data/personas.v1.json",
        "samples/demo-run/events.jsonl",
        "docs/gates/phase-0.md",
    ],
)
def test_files_meant_for_git_are_not_ignored(path: str) -> None:
    assert check_ignore(path) == 1, f"{path} must stay committable"


B6_PATHS = [
    "CLAUDE.md",
    "PROGRESS.md",
    "README.md",
    "LICENSE",
    ".env.example",
    ".gitignore",
    ".python-version",
    "pyproject.toml",
    "uv.lock",
    "Makefile",
    "prompts/README.md",
    "scripts/gate.py",
    "scripts/gates.yaml",
    "scripts/secret_scan.py",
    "scripts/hooks/pre-commit",
    "docs/DECISIONS.md",
    "docs/ARCHITECTURE.md",
    "docs/EXPERIMENT.md",
    "docs/RESULTS.md",
    "docs/API.md",
    "docs/MANUAL_SETUP.md",
    "docs/DEPLOY.md",
    "docs/AI_TOOLS.md",
    "docs/DEMO_SCRIPT.md",
    "docs/gates",
    "docs/screenshots",
    "data",
    "backend/flagtown/__init__.py",
    "backend/flagtown/main.py",
    "backend/flagtown/config.py",
    "backend/flagtown/logging.py",
    "backend/flagtown/cli.py",
    "backend/flagtown/api/__init__.py",
    "backend/flagtown/api/health.py",
    "backend/flagtown/core/__init__.py",
    "backend/flagtown/core/errors.py",
    "backend/flagtown/personas/__init__.py",
    "backend/flagtown/flags/__init__.py",
    "backend/flagtown/stall/__init__.py",
    "backend/flagtown/agents/__init__.py",
    "backend/flagtown/sim/__init__.py",
    "backend/flagtown/mayor/__init__.py",
    "backend/flagtown/store/__init__.py",
    "tests/phase0",
    "tests/fixtures",
    "tests/golden",
    "frontend/README.md",
]


@pytest.mark.parametrize("path", B6_PATHS)
def test_b6_layout_exists(path: str) -> None:
    assert (REPO_ROOT / path).exists(), f"missing {path}"


def test_license_is_mit() -> None:
    text = (REPO_ROOT / "LICENSE").read_text()
    assert text.startswith("MIT License")
    assert "Permission is hereby granted, free of charge" in text


def test_python_version_is_pinned_to_312() -> None:
    assert (REPO_ROOT / ".python-version").read_text().strip() == "3.12"
