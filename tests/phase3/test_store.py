"""Gate 3 (extra) · SQLite store (B18): the 7 tables exist after startup; runs are persisted."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import inspect

from flagtown.main import create_app
from flagtown.store.db import make_engine


def test_all_b18_tables_are_created_on_startup(settings) -> None:
    with TestClient(create_app(settings)):
        pass
    tables = set(inspect(make_engine(settings.database_url)).get_table_names())
    assert {
        "runs",
        "citizens",
        "decisions",
        "memos",
        "proposals",
        "audit_log",
        "flagsmith_results",
    } <= tables


def test_startup_loads_the_400_citizens(settings) -> None:
    with TestClient(create_app(settings)) as client:
        repo = client.app.state.repo
        assert repo.count_citizens() == 400
