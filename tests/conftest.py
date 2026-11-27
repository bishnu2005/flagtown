"""Shared pytest setup for every FlagTown phase."""

from __future__ import annotations

import pytest


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Live checks (real Flagsmith / LLM) run only when a marker expression is given.

    The gate always passes `-m "not live"` or `-m live` explicitly, and treats a skipped or
    missing required live check as a FAIL. A bare `pytest` run just skips them.
    """
    if config.option.markexpr:
        return
    skip_live = pytest.mark.skip(
        reason="live check: run it with `make gate P=<n>` or `pytest -m live`"
    )
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Remove every FlagTown setting from the process env, so a test sees only the env file it picks."""
    from flagtown.config import ENV_FILE_VAR, Settings

    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    monkeypatch.delenv(ENV_FILE_VAR, raising=False)
    return monkeypatch
