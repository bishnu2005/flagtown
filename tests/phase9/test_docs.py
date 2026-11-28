"""Gate 9 · the docs a judge reads, and a fresh clone that works (Part C, Phase 9).

- README: every required section, real content (no placeholders), a real screenshot, and the
  sample-size maths behind the problem.
- Every relative link in the docs resolves.
- The secret scan passes on the full git history.
- RESULTS.md cites where the official result came from, for the official run.
- ARCHITECTURE.md has a component diagram and a citizen-visit sequence diagram (Mermaid).
- DEMO_SCRIPT.md fits in 3 minutes; AI_TOOLS.md and MANUAL_SETUP.md are complete.
- A fresh clone sets up, passes the offline doctor and completes a mock run.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DOCS = REPO / "docs"
README = REPO / "README.md"
TAGLINE = "A/B tests tell you which version won. FlagTown tells you why — before you have traffic."
SECTIONS = [
    "Problem",
    "Solution",
    "How Flagsmith is used",
    "Experiment design",
    "Results",
    "Architecture",
    "Quickstart",
    "CLI",
    "API",
    "Limitations and ethics",
    "AI tools used",
    "License",
]
PLACEHOLDER = re.compile(
    r"_(Written|See [^_]*\(Phase|Screenshot placeholder)[^_]*_|Written in Phase 9"
)
LINK = re.compile(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)\)|!\[[^\]]*\]\(([^)\s]+)\)")


def prose(path: Path) -> str:
    """A Markdown file without its fenced code blocks and inline code."""
    text = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def doc_files() -> list[Path]:
    files = [README, REPO / "PROGRESS.md", REPO / "frontend" / "README.md"]
    files += sorted(DOCS.rglob("*.md")) + sorted((REPO / "samples").rglob("*.md"))
    return [f for f in files if f.is_file()]


def test_the_readme_has_every_required_section_with_real_content() -> None:
    text = README.read_text(encoding="utf-8")
    assert text.startswith("# FlagTown\n")
    assert TAGLINE in text.split("## ")[0]
    headings = re.findall(r"^## (.+?)\s*$", text, re.M)
    missing = [s for s in SECTIONS if s not in headings]
    assert missing == [], f"README is missing sections: {missing}"
    assert not PLACEHOLDER.search(text), PLACEHOLDER.search(text)
    problem = text.split("## Problem", 1)[1].split("\n## ", 1)[0]
    assert "31,000" in problem and "80%" in problem and "0.05" in problem
    shots = re.findall(r"!\[[^\]]+\]\((docs/screenshots/[^)]+)\)", text)
    assert shots, "the README shows a real screenshot"
    for shot in shots:
        assert (REPO / shot).is_file(), shot


def test_every_relative_link_in_the_docs_resolves() -> None:
    broken = []
    for path in doc_files():
        for match in LINK.finditer(prose(path)):
            target = match.group(1) or match.group(2)
            if re.match(r"^(https?:|mailto:|#)", target):
                continue
            resolved = (path.parent / target.split("#", 1)[0]).resolve()
            if not resolved.exists():
                broken.append(f"{path.relative_to(REPO)} → {target}")
    assert broken == [], broken


def test_the_secret_scan_passes_on_the_full_history() -> None:
    result = subprocess.run(
        ["uv", "run", "python", "scripts/secret_scan.py", "--history", "--tree"],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]


def test_results_cite_the_source_of_the_official_result() -> None:
    marker = DOCS / "gates" / "phase-7-run.json"
    assert marker.is_file(), (
        "the official run's id is recorded by Gate 7 (docs/gates/phase-7-run.json)"
    )
    run_id = json.loads(marker.read_text(encoding="utf-8"))["run_id"]
    text = (DOCS / "RESULTS.md").read_text(encoding="utf-8")
    assert run_id in text
    assert re.search(r"Source:\s*\**`?(flagsmith_api|entered_from_dashboard)", text), (
        "cite the source"
    )
    assert "local mirror" in text.lower() and not PLACEHOLDER.search(text)


def test_the_architecture_shows_components_and_a_citizen_visit() -> None:
    text = (DOCS / "ARCHITECTURE.md").read_text(encoding="utf-8")
    diagrams = re.findall(r"```mermaid\n(.*?)```", text, re.S)
    assert any(d.lstrip().startswith(("flowchart", "graph")) for d in diagrams)
    visits = [d for d in diagrams if d.lstrip().startswith("sequenceDiagram")]
    assert visits, "a sequence diagram of one citizen's visit"
    for call in ("get_experiment_flag", "track_event", "add_to_cart"):
        assert call in visits[0], call
    assert not PLACEHOLDER.search(text)


def test_the_demo_script_fits_in_three_minutes() -> None:
    text = (DOCS / "DEMO_SCRIPT.md").read_text(encoding="utf-8")
    stamps = [int(m) * 60 + int(s) for m, s in re.findall(r"\b(\d):(\d{2})\b", text)]
    assert len(stamps) >= 6, "timed beats"
    assert stamps == sorted(stamps) and max(stamps) <= 180
    for beat in ("problem", "Flagsmith", "Mayor", "approve"):
        assert beat.lower() in text.lower(), beat


def test_ai_tools_disclose_every_model_and_prompt() -> None:
    text = (DOCS / "AI_TOOLS.md").read_text(encoding="utf-8")
    frozen = json.loads(
        re.search(
            r"```json frozen\n(.*?)```", (DOCS / "EXPERIMENT.md").read_text(encoding="utf-8"), re.S
        ).group(1)
    )
    assert frozen["model"] in text and "Claude Code" in text
    for prompt in re.findall(r"\(\.\./(backend/[^)]+\.md)\)", text):
        assert (REPO / prompt).is_file(), prompt
    assert "citizen_prompt.md" in text and "mayor_v2.md" in text


def test_manual_setup_covers_every_manual_task() -> None:
    text = (DOCS / "MANUAL_SETUP.md").read_text(encoding="utf-8")
    for n in range(1, 16):
        assert f"MT-{n:02d}" in text, f"MT-{n:02d}"
    assert not PLACEHOLDER.search(text) and "Phase 9 tidies" not in text


def test_a_fresh_clone_sets_up_and_runs_offline() -> None:
    target = REPO / "runs" / "_fresh_clone"
    shutil.rmtree(target, ignore_errors=True)
    env = {k: v for k, v in os.environ.items() if k not in {"VIRTUAL_ENV", "FLAGTOWN_ENV_FILE"}}
    from flagtown.config import Settings

    for name in Settings.model_fields:
        env.pop(name.upper(), None)

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            args, cwd=target, env=env, capture_output=True, text=True, timeout=600
        )
        assert result.returncode == 0, f"{args}: {result.stdout[-3000:]}{result.stderr[-3000:]}"
        return result

    try:
        subprocess.run(["git", "clone", "--quiet", str(REPO), str(target)], check=True, timeout=300)
        run("make", "setup")
        run("uv", "run", "flagtown", "doctor", "--offline")
        finished = run(
            "uv", "run", "flagtown", "run", "--env", "development", "--size", "10", "--mode", "mock"
        )
        assert "completed" in finished.stdout, finished.stdout[-2000:]
    finally:
        shutil.rmtree(target, ignore_errors=True)
