"""The town UI (frontend/): clean source, real data only, and in step with the backend.

- No `//` anywhere in the UI's own files (the user's rule): no line comments, and every URL is
  relative to the page, so the UI talks only to the server that served it.
- Exact dependency versions, with a lockfile.
- Every endpoint the UI calls exists in the API (no invented routes).
- The UI hard-codes no scenario data: variant names, items, flags and experiment names all come
  from the API, so any scenario pack works (D-030).
- It shows small samples with the Mayor's own cutoff.
- Its own type check, tests (on the committed recording) and build pass, and the API serves
  the build at /town/.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from flagtown.api.docs import app_routes
from flagtown.mayor.analyze import MIN_N
from flagtown.scenarios import available, get_scenario

REPO = Path(__file__).resolve().parents[2]
UI = REPO / "frontend"
GENERATED = {"node_modules", "dist", ".npm-cache"}
DECISION_VALUES = {"add_to_cart", "leave"}


def ui_files() -> list[Path]:
    """Every file the UI's authors wrote (not dependencies, builds or the lockfile)."""
    return sorted(
        p
        for p in UI.rglob("*")
        if p.is_file()
        and not GENERATED.intersection(p.relative_to(UI).parts)
        and p.name != "package-lock.json"
    )


def app_sources() -> list[Path]:
    """The UI's application code: what ships to the browser (tests excluded)."""
    return [
        p
        for p in (UI / "src").rglob("*")
        if p.suffix in {".ts", ".tsx", ".css"}
        and not p.name.endswith(".test.ts")
        and p.name != "recordings.ts"
    ]


def npm() -> str:
    found = shutil.which("npm")
    assert found, "npm isn't on PATH: install Node (brew install node), then make ui-setup"
    assert (UI / "node_modules").is_dir(), "frontend dependencies missing: run make ui-setup"
    return found


def test_no_double_slash_anywhere_in_the_ui() -> None:
    files = ui_files()
    assert len(files) >= 10, files
    offenders = [str(p.relative_to(REPO)) for p in files if "//" in p.read_text(encoding="utf-8")]
    assert offenders == [], f"'//' found in {offenders}"


def test_dependencies_are_pinned_and_locked() -> None:
    package = json.loads((UI / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((UI / "package-lock.json").read_text(encoding="utf-8"))
    declared = {**package["dependencies"], **package["devDependencies"]}
    for name, version in declared.items():
        assert re.fullmatch(r"\d+\.\d+\.\d+", version), f"{name} isn't pinned exactly: {version}"
        assert lock["packages"][f"node_modules/{name}"]["version"] == version, name
    assert lock["packages"][""]["dependencies"] == package["dependencies"]
    assert lock["packages"][""]["devDependencies"] == package["devDependencies"]


def ui_paths() -> set[str]:
    """Every API or WebSocket path in the UI's code, with ${...} as {}."""
    found: set[str] = set()
    for path in app_sources():
        for match in re.finditer(r"[\"`](/(?:api|ws)/[^\"`?]*)", path.read_text(encoding="utf-8")):
            found.add(re.sub(r"\$\{[^}]*\}", "{}", match.group(1)))
    return found


def test_every_endpoint_the_ui_calls_exists(client: TestClient) -> None:
    routes = {re.sub(r"\{[^}]+\}", "{}", path) for _, path, _ in app_routes(client.app)}
    called = ui_paths()
    assert len(called) >= 15, sorted(called)
    assert called <= routes, f"the UI calls routes the API doesn't have: {sorted(called - routes)}"


def test_the_ui_hard_codes_no_scenario_data() -> None:
    banned: set[str] = set()
    for key in available():
        spec = get_scenario(key).spec
        banned |= {key, spec.name, spec.experiment.name, spec.experiment.flag}
        banned |= {v.value for v in spec.experiment.variants}
        banned |= {item.id for item in spec.items}
        if spec.experiment.metric_event not in DECISION_VALUES:
            banned.add(spec.experiment.metric_event)
        if spec.followup is not None:
            banned.add(spec.followup.flag)
    hits = [
        f"{p.relative_to(REPO)}: {word}"
        for p in app_sources()
        for word in sorted(banned)
        if re.search(
            rf"(?<![A-Za-z0-9_]){re.escape(word)}(?![A-Za-z0-9_])", p.read_text(encoding="utf-8")
        )
    ]
    assert hits == [], hits


def test_small_samples_use_the_mayors_cutoff() -> None:
    source = (UI / "src" / "format.ts").read_text(encoding="utf-8")
    match = re.search(r"export const SMALL_SAMPLE = (\d+);", source)
    assert match and int(match.group(1)) == MIN_N


def test_the_ui_type_checks_and_its_tests_pass() -> None:
    result = subprocess.run(
        [npm(), "run", "check"], cwd=UI, capture_output=True, text=True, timeout=300
    )
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-4000:]
    assert re.search(r"Tests\s+\d+ passed", result.stdout), result.stdout[-2000:]


def test_the_api_serves_the_built_ui(make_client, tmp_path: Path) -> None:
    out = tmp_path / "dist"
    result = subprocess.run(
        [npm(), "exec", "--", "vite", "build", "--outDir", str(out), "--emptyOutDir"],
        cwd=UI,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-4000:]
    with make_client(frontend_dir=out) as client:
        page = client.get("/town/")
        assert page.status_code == 200
        scripts = re.findall(r'src="(/town/assets/[^"]+\.js)"', page.text)
        styles = re.findall(r'href="(/town/assets/[^"]+\.css)"', page.text)
        assert scripts and styles, page.text
        for asset in scripts + styles:
            response = client.get(asset)
            assert response.status_code == 200, asset
            assert len(response.content) > 1000, asset


@pytest.mark.parametrize("name", ["index.html", "vite.config.ts", "package.json"])
def test_the_ui_project_files_exist(name: str) -> None:
    assert (UI / name).is_file()


def test_the_docker_image_builds_the_ui_where_the_api_looks_for_it() -> None:
    from flagtown.main import FRONTEND_DIST

    dockerfile = (REPO / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^FROM node:\d+\.\d+\.\d+-slim AS ui$", dockerfile, re.M), "pinned Node stage"
    assert "RUN npm ci" in dockerfile and "RUN npm run build" in dockerfile
    assert "COPY --from=ui /ui/dist ./frontend/dist" in dockerfile
    assert dockerfile.index("WORKDIR /app") < dockerfile.index("COPY --from=ui")
    assert FRONTEND_DIST == REPO / "frontend" / "dist", "the image's /app mirrors the repo root"
