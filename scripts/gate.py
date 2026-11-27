#!/usr/bin/env python3
"""FlagTown phase gate (CLAUDE.md A2 + A2.1).

    uv run python scripts/gate.py --phase N [--confirm H1,H2] [--skip-live-only-for-dev]

In order, it runs: ruff lint and format check, the secret scan (tree + full history), every
offline test from phase 0 to N, and phase N's live checks (real Flagsmith / LLM). Then it lists
phase N's human checks. It writes docs/gates/phase-N.md and prints the gate block (D2).
Exit code 0 only on a full pass, including human confirmations.

Rules it enforces:
- a skipped offline test FAILS unless gates.yaml lists it under allow_skip, with a reason;
- a required live check that fails, skips, or finds no tests FAILS;
- the gate never edits tests or sources: it fingerprints them before and after, and FAILS if
  anything changed while it ran.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shlex
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from secret_scan import mask_text  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
GATES_FILE = ROOT / "scripts" / "gates.yaml"
REPORT_DIR = ROOT / "docs" / "gates"
STATE_DIR = ROOT / ".gate_state"
IST = ZoneInfo("Asia/Kolkata")
WATCHED = ("backend", "tests", "scripts", "pyproject.toml", "uv.lock", "Makefile", ".env.example")
MAX_ATTEMPTS = 3
TAIL_LINES = 80
ICON = {"pass": "✅", "fail": "❌", "na": "N.A."}


class UsageError(Exception):
    """Bad arguments or gates.yaml: exit code 2, nothing is run."""


@dataclass
class Check:
    group: str  # lint | secrets | offline | live | integrity
    name: str
    status: str  # pass | fail | na
    detail: str = ""
    seconds: float = 0.0
    output: str = ""
    blocking: bool = True


@dataclass
class Tests:
    passed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.passed) + len(self.failed) + len(self.skipped)


# ---------------------------------------------------------------------------- helpers


def run(cmd: list[str], timeout: int = 1800) -> tuple[int, str, float]:
    start = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        code, out = proc.returncode, proc.stdout + proc.stderr
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or b""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        code, out = 124, f"timed out after {timeout}s\n{partial}"
    except FileNotFoundError as exc:
        code, out = 127, str(exc)
    return code, mask_text(out), time.monotonic() - start


def tail(text: str, lines: int = TAIL_LINES) -> str:
    parts = text.strip().splitlines()
    return "\n".join(parts[-lines:])


def short_name(classname: str, name: str) -> str:
    module = classname.removeprefix("tests.").replace(".", "/")
    return f"{module}::{name}" if module else name


def parse_junit(path: Path) -> Tests:
    tests = Tests()
    if not path.exists():
        return tests
    for case in ET.parse(path).iter("testcase"):
        name = short_name(case.get("classname", ""), case.get("name", ""))
        if case.find("failure") is not None or case.find("error") is not None:
            tests.failed.append(name)
        elif (skipped := case.find("skipped")) is not None:
            tests.skipped.append((name, skipped.get("message", "")))
        else:
            tests.passed.append(name)
    return tests


def run_pytest(paths: list[str], markexpr: str) -> tuple[int, str, float, Tests, list[str]]:
    existing = [p for p in paths if (ROOT / p).exists()]
    missing = [p for p in paths if p not in existing]
    if not existing:
        return 5, "", 0.0, Tests(), missing
    with tempfile.TemporaryDirectory() as tmp:
        junit = Path(tmp) / "junit.xml"
        code, out, secs = run(
            [
                sys.executable,
                "-m",
                "pytest",
                *existing,
                "-m",
                markexpr,
                "-p",
                "no:cacheprovider",
                f"--junitxml={junit}",
                "-q",
                "--color=no",
                "-rfEs",
            ]
        )
        tests = parse_junit(junit)
    return code, out, secs, tests, missing


def fingerprint() -> dict[str, str]:
    digests: dict[str, str] = {}
    for entry in WATCHED:
        base = ROOT / entry
        if base.is_file():
            files = [base]
        elif base.is_dir():
            files = sorted(p for p in base.rglob("*") if p.is_file())
        else:
            files = []
        for path in files:
            rel = path.relative_to(ROOT).as_posix()
            if "__pycache__" in rel or rel.endswith((".pyc", ".pyo")):
                continue
            digests[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def git_state() -> str:
    code, out, _ = run(["git", "rev-parse", "--short", "HEAD"], timeout=30)
    sha = out.strip() if code == 0 else "no commits yet"
    _, status, _ = run(["git", "status", "--porcelain"], timeout=30)
    return f"{sha} (+ uncommitted changes)" if status.strip() else sha


def update_attempts(phase: int, signature: list[str] | None) -> int:
    path = STATE_DIR / f"phase-{phase}.json"
    if signature is None:
        path.unlink(missing_ok=True)
        return 0
    STATE_DIR.mkdir(exist_ok=True)
    previous = json.loads(path.read_text()) if path.exists() else {}
    same = previous.get("signature") == signature
    attempts = previous.get("attempts", 0) + 1 if same else 1
    path.write_text(json.dumps({"signature": signature, "attempts": attempts}, indent=2) + "\n")
    return attempts


# ---------------------------------------------------------------------------- config


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="gate.py", description="Run a FlagTown phase gate.")
    parser.add_argument("--phase", type=int, required=True, help="phase number, 0-9")
    parser.add_argument("--confirm", default="", help="human checks you confirmed, e.g. H1,H2")
    parser.add_argument(
        "--skip-live-only-for-dev",
        action="store_true",
        help="skip optional live checks (refused when the phase has required live checks)",
    )
    return parser.parse_args(argv)


def load_phase(number: int) -> tuple[dict[int, Any], dict[str, Any]]:
    phases = yaml.safe_load(GATES_FILE.read_text())["phases"]
    if number not in phases:
        raise UsageError(f"unknown phase {number}; gates.yaml defines {sorted(phases)}")
    return phases, phases[number]


def confirmed_ids(raw: str, number: int, phase: dict[str, Any]) -> set[str]:
    known = {check["id"] for check in phase["human"]}
    given = {part.strip().upper() for part in raw.split(",") if part.strip()}
    unknown = given - known
    if unknown:
        raise UsageError(
            f"unknown human check id(s) for phase {number}: {', '.join(sorted(unknown))} "
            f"(this phase has: {', '.join(sorted(known)) or 'none'})"
        )
    return given


# ---------------------------------------------------------------------------- checks


def lint_checks() -> list[Check]:
    checks = []
    for label, cmd in (
        ("ruff check", [sys.executable, "-m", "ruff", "check", "."]),
        ("ruff format --check", [sys.executable, "-m", "ruff", "format", "--check", "."]),
    ):
        code, out, secs = run(cmd)
        ok = code == 0
        checks.append(
            Check("lint", label, "pass" if ok else "fail", f"exit {code}", secs, "" if ok else out)
        )
    return checks


def secret_check() -> Check:
    code, out, secs = run([sys.executable, "scripts/secret_scan.py", "--tree", "--history"])
    ok = code == 0
    return Check(
        "secrets",
        "secret scan (tree + history)",
        "pass" if ok else "fail",
        out.strip().splitlines()[0] if out.strip() else f"exit {code}",
        secs,
        "" if ok else out,
    )


def offline_check(phases: dict[int, Any], number: int) -> tuple[Check, Tests]:
    paths = [p for n in range(number + 1) for p in phases[n]["offline"]]
    allowed = [a for n in range(number + 1) for a in phases[n].get("allow_skip", [])]
    code, out, secs, tests, missing = run_pytest(paths, "not live")
    bad_skips = [
        (name, reason)
        for name, reason in tests.skipped
        if not any(entry["test"] in name for entry in allowed)
    ]
    problems = []
    if missing:
        problems.append(f"missing test dirs: {', '.join(missing)}")
    if tests.failed:
        problems.append(f"failed: {', '.join(tests.failed)}")
    if bad_skips:
        problems.append("skipped (not allowed): " + ", ".join(n for n, _ in bad_skips))
    if tests.total == 0:
        problems.append("no tests ran")
    if code not in (0, 1) and not tests.failed:
        problems.append(f"pytest exited {code}")
    ok = not problems and code == 0
    detail = f"{len(tests.passed)}/{tests.total}"
    if problems:
        detail += "   " + " · ".join(problems)
    return Check(
        "offline",
        f"offline tests (phases 0–{number})",
        "pass" if ok else "fail",
        detail,
        secs,
        "" if ok else out,
    ), tests


def live_checks(phase: dict[str, Any], skip_optional: bool) -> list[Check]:
    live = phase.get("live") or {}
    required = bool(live.get("required"))
    pytest_paths = live.get("pytest") or []
    commands = live.get("commands") or []
    if not pytest_paths and not commands:
        return [Check("live", "live checks", "na", "no live checks in this phase", blocking=False)]
    if skip_optional:
        return [
            Check(
                "live", "live checks", "na", "skipped by --skip-live-only-for-dev", blocking=False
            )
        ]
    checks = []
    if pytest_paths:
        code, out, secs, tests, missing = run_pytest(pytest_paths, "live")
        problems = []
        if missing:
            problems.append(f"missing: {', '.join(missing)}")
        if tests.total == 0:
            problems.append("no live tests found")
        if tests.failed:
            problems.append(f"failed: {', '.join(tests.failed)}")
        if tests.skipped:
            problems.append(
                "skipped (a required live check can't skip): "
                + ", ".join(n for n, _ in tests.skipped)
            )
        ok = not problems and code == 0
        detail = f"{len(tests.passed)}/{tests.total}" + (
            "   " + " · ".join(problems) if problems else ""
        )
        checks.append(
            Check(
                "live",
                f"pytest -m live {' '.join(pytest_paths)}",
                "pass" if ok else "fail",
                detail,
                secs,
                "" if ok else out,
                blocking=required,
            )
        )
    for command in commands:
        code, out, secs = run(shlex.split(command), timeout=600)
        ok = code == 0
        checks.append(
            Check(
                "live",
                command,
                "pass" if ok else "fail",
                f"exit {code}",
                secs,
                out if not ok else tail(out, 40),
                blocking=required,
            )
        )
    return checks


# ---------------------------------------------------------------------------- report


def line_for(checks: list[Check]) -> str:
    if all(c.status == "na" for c in checks):
        return "N.A. (" + "; ".join(c.detail for c in checks) + ")"
    return " · ".join(f"{ICON[c.status]} {c.name} ({c.detail})" for c in checks)


def build_block(
    number: int,
    phase: dict[str, Any],
    checks: list[Check],
    human: list[tuple[str, str, bool]],
    verdict: str,
    headline: str,
    commit: str,
    now: str,
) -> str:
    by_group: dict[str, list[Check]] = {}
    for check in checks:
        by_group.setdefault(check.group, []).append(check)
    lint_ok = all(c.status == "pass" for c in by_group.get("lint", []))
    offline = by_group["offline"][0]
    secrets_ok = all(c.status == "pass" for c in by_group.get("secrets", []))
    lines = [
        f"🚦 GATE {number} — {phase['name']}: {headline}",
        f"Time: {now} · Commit: {commit}",
        f"Lint/format: {'✅' if lint_ok else '❌'}",
        f"Offline tests (phases 0–{number}): {offline.detail.split('   ')[0]} "
        f"{ICON[offline.status]}"
        + (f"   {offline.detail.split('   ', 1)[1]}" if "   " in offline.detail else ""),
        f"Live checks: {line_for(by_group['live'])}",
        f"Secret scan: {'✅' if secrets_ok else '❌'}",
    ]
    for integrity in by_group.get("integrity", []):
        lines.append(f"Gate integrity: {ICON[integrity.status]} {integrity.detail}")
    if human:
        first = True
        for check_id, text, done in human:
            state = "✅ confirmed" if done else "⏳ waiting"
            prefix = "Human checks: " if first else "              "
            lines.append(f"{prefix}{check_id} {text} {state}")
            first = False
    else:
        lines.append("Human checks: none for this phase")
    lines.append(f"Verdict: {verdict}")
    return "\n".join(lines)


def write_report(
    number: int,
    phase: dict[str, Any],
    block: str,
    checks: list[Check],
    tests: Tests,
    argv: list[str],
) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORT_DIR / f"phase-{number}.md"
    rows = "\n".join(
        f"| {c.group} | `{c.name}` | {ICON[c.status]} | {c.seconds:.1f} s | {c.detail} |"
        for c in checks
    )
    test_lines = "\n".join(
        [f"- ✅ `{n}`" for n in tests.passed]
        + [f"- ❌ `{n}`" for n in tests.failed]
        + [f"- ⏭ `{n}` ({reason})" for n, reason in tests.skipped]
    )
    failures = "\n\n".join(
        f"#### {c.name}\n\n```text\n{tail(c.output)}\n```" for c in checks if c.status == "fail"
    )
    body = [
        f"# Gate {number} — {phase['name']}",
        "",
        "```text",
        block,
        "```",
        "",
        "## Checks",
        "",
        "| Group | Check | Result | Time | Detail |",
        "|---|---|---|---|---|",
        rows,
        "",
        f"## Offline tests ({tests.total})",
        "",
        "<details><summary>Every test in this run</summary>",
        "",
        test_lines or "_none_",
        "",
        "</details>",
    ]
    if failures:
        body += ["", "## Failure output (last lines, secrets masked)", "", failures]
    body += [
        "",
        "## Run info",
        "",
        f"- Command: `uv run python scripts/gate.py {' '.join(argv)}`",
        f"- Python {platform.python_version()} on {platform.system()} {platform.machine()}",
        "- Written by scripts/gate.py; the gate never edits tests or sources.",
        "",
    ]
    path.write_text("\n".join(body))
    return path


# ---------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    args = parse_args(argv)
    try:
        phases, phase = load_phase(args.phase)
        confirmed = confirmed_ids(args.confirm, args.phase, phase)
        if args.skip_live_only_for_dev and phase["live"]["required"]:
            raise UsageError(
                f"--skip-live-only-for-dev is not allowed for phase {args.phase}: "
                "it has required live checks"
            )
    except UsageError as exc:
        print(f"gate: {exc}", file=sys.stderr)
        return 2

    print(f"🚦 Running gate {args.phase} — {phase['name']} …", flush=True)
    before = fingerprint()
    checks: list[Check] = []
    checks += lint_checks()
    checks.append(secret_check())
    offline, tests = offline_check(phases, args.phase)
    checks.append(offline)
    checks += live_checks(phase, args.skip_live_only_for_dev)
    after = fingerprint()
    if before != after:
        changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        checks.append(
            Check(
                "integrity",
                "sources unchanged",
                "fail",
                "files changed during the gate: " + ", ".join(changed[:20]),
            )
        )

    human = [(h["id"], h["text"], h["id"] in confirmed) for h in phase["human"]]
    failing = [c for c in checks if c.status == "fail" and c.blocking]
    waiting = [check_id for check_id, _, done in human if not done]
    if failing:
        attempts = update_attempts(
            args.phase, sorted(f"{c.group}:{c.name}:{c.detail}" for c in failing)
        )
        headline = "FAIL"
        if attempts >= MAX_ATTEMPTS:
            verdict = (
                f"FAIL → {attempts} failed attempts on the same failure: stop and "
                "present 2–3 options (A2 step 5)"
            )
        else:
            verdict = f"FAIL → fixing (attempt {attempts}/{MAX_ATTEMPTS})"
    elif waiting:
        update_attempts(args.phase, None)
        headline = "PENDING"
        verdict = (
            "PENDING → every automated and live check passes; waiting for human "
            f"checks {', '.join(waiting)} (reply `confirm {' '.join(waiting)}`)"
        )
    else:
        update_attempts(args.phase, None)
        headline = "PASS"
        verdict = 'PASS → waiting for "proceed"'

    now = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    block = build_block(args.phase, phase, checks, human, verdict, headline, git_state(), now)
    report = write_report(args.phase, phase, block, checks, tests, argv)
    print(block)
    for check in failing:
        print(f"\n--- {check.name} (last lines) ---\n{tail(check.output, 30)}")
    print(f"\nReport: {report.relative_to(ROOT)}")
    return 0 if headline == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
