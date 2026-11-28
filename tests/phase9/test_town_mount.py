"""The built town UI is served at /town/ from the API's own origin, only once it's built."""

from __future__ import annotations

from pathlib import Path


def test_the_built_ui_is_served_at_town(make_client, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>FlagTown</title>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("export {};", encoding="utf-8")
    with make_client(frontend_dir=dist) as client:
        page = client.get("/town/")
        assert page.status_code == 200 and "<title>FlagTown</title>" in page.text
        assert client.get("/town/assets/app.js").status_code == 200
        assert client.get("/api/health").status_code == 200, "the API is unaffected"


def test_no_ui_route_exists_until_the_ui_is_built(make_client, tmp_path: Path) -> None:
    with make_client(frontend_dir=tmp_path / "missing") as client:
        assert client.get("/town/").status_code == 404
    with make_client(frontend_dir=None) as client:
        assert client.get("/town/").status_code == 404
