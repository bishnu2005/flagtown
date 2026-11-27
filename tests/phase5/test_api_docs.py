"""Gate 5 · docs/API.md matches the API: a test regenerates it from the OpenAPI schema and diffs."""

from __future__ import annotations

import difflib
from pathlib import Path

from support.api import app_routes

from flagtown.api.docs import render_api_markdown
from flagtown.core.events import EVENT_TYPES
from flagtown.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]
API_MD = REPO_ROOT / "docs" / "API.md"


def test_api_md_matches_generated_openapi(settings) -> None:
    generated = render_api_markdown(create_app(settings))
    current = API_MD.read_text(encoding="utf-8")
    diff = "".join(
        difflib.unified_diff(
            current.splitlines(keepends=True),
            generated.splitlines(keepends=True),
            "docs/API.md (committed)",
            "docs/API.md (generated)",
        )
    )
    assert not diff, f"docs/API.md is out of date; run `make api-docs`.\n{diff[:4000]}"


def test_api_md_documents_every_route_and_ws_event(settings) -> None:
    text = API_MD.read_text(encoding="utf-8")
    for method, path in app_routes(create_app(settings)):
        assert f"`{method} {path}`" in text, (method, path)
    for event_type in EVENT_TYPES:
        assert f"`{event_type}`" in text, event_type
    assert '{ "error": { "code"' in text or '{"error": {"code"' in text
