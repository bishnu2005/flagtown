"""Gate 5 · CORS headers are present for the configured origins (B7 CORS_ORIGINS), and only those."""

from __future__ import annotations


def test_cors_headers_for_configured_origins(client, settings) -> None:
    assert settings.cors_origin_list == ["http://localhost:5173", "http://localhost:3000"]
    for origin in settings.cors_origin_list:
        preflight = client.options(
            "/api/runs",
            headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
        )
        assert preflight.status_code == 200, preflight.text
        assert preflight.headers["access-control-allow-origin"] == origin
        assert "POST" in preflight.headers["access-control-allow-methods"]
        simple = client.get("/api/health", headers={"Origin": origin})
        assert simple.headers["access-control-allow-origin"] == origin


def test_no_cors_header_for_unknown_origin(client) -> None:
    evil = "https://evil.example"
    simple = client.get("/api/health", headers={"Origin": evil})
    assert simple.status_code == 200 and "access-control-allow-origin" not in simple.headers
    preflight = client.options(
        "/api/runs", headers={"Origin": evil, "Access-Control-Request-Method": "POST"}
    )
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
