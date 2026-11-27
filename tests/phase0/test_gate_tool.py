"""Gate 0 · the gate machinery itself (A2.1): gates.yaml covers every phase; bad use is refused."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
GATE = REPO_ROOT / "scripts" / "gate.py"
GATES = yaml.safe_load((REPO_ROOT / "scripts" / "gates.yaml").read_text())


def run_gate(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(GATE), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_gates_yaml_covers_phases_0_to_9() -> None:
    phases = GATES["phases"]
    assert sorted(phases) == list(range(10))
    for number, phase in phases.items():
        assert phase["name"], number
        assert phase["priority"] in {"MUST", "SHOULD"}, number
        assert phase["offline"] == [f"tests/phase{number}"], number
        for check in phase["human"]:
            assert check["id"].startswith("H") and check["text"], number
    assert phases[8]["priority"] == "SHOULD"


def test_live_checks_are_required_where_part_c_says_so() -> None:
    required = {n for n, phase in GATES["phases"].items() if phase["live"]["required"]}
    assert required == {1, 2, 4, 5, 6, 7}
    assert "uv run flagtown doctor --env development" in GATES["phases"][1]["live"]["commands"]


def test_gate_refuses_skip_live_flag_when_live_checks_are_required() -> None:
    result = run_gate("--phase", "1", "--skip-live-only-for-dev")
    assert result.returncode == 2
    assert "required live checks" in result.stderr


def test_gate_rejects_unknown_human_check_ids() -> None:
    result = run_gate("--phase", "0", "--confirm", "H7")
    assert result.returncode == 2
    assert "H7" in result.stderr


def test_gate_rejects_unknown_phase() -> None:
    result = run_gate("--phase", "12")
    assert result.returncode == 2
