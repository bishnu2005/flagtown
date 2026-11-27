"""Gate 6 · LIVE: `flagtown results fetch` reads the real Development experiment (D-026, D-029).

It's read-only: the experiment's results endpoint, mapped onto FlagsmithResultIn, with nothing
recorded. It has to match the experiment Flagsmith lists, and n/sum must be consistent.
"""

from __future__ import annotations

import pytest

from flagtown.config import load_settings
from flagtown.experiment import EXPERIMENT_NAME
from flagtown.flags.admin import AdminApi
from flagtown.mayor.results import fetch_result

pytestmark = pytest.mark.live


def test_fetch_reads_the_development_experiment() -> None:
    settings = load_settings()
    for needed in ("flagsmith_admin_api_key", "flagsmith_project_id"):
        if not getattr(settings, needed):
            pytest.fail(f"{needed.upper()} is not set: a required live check can't skip")
    body = fetch_result(settings, "development")
    assert body.source == "flagsmith_api"
    assert set(body.variants) == {"a_la_carte", "combo_first"}  # "control" mapped to a_la_carte
    for name, block in body.variants.items():
        assert block.exposures > 0, name
        assert 0 <= block.conversions <= block.exposures, name
        assert block.conversion_rate == pytest.approx(block.conversions / block.exposures, abs=1e-9)
    assert body.raw["results"]["as_of"]  # Flagsmith's own computation time
    api = AdminApi(settings)
    try:
        key = api.environment_key("Development")
        listed = [e for e in api.experiments(key) if e.get("name") == EXPERIMENT_NAME]
    finally:
        api.close()
    assert [e["id"] for e in listed] == [body.experiment_id]
    print(
        "\nDevelopment experiment "
        + ", ".join(f"{n}: {b.conversions}/{b.exposures}" for n, b in body.variants.items())
        + f" (as of {body.raw['results']['as_of']})"
    )
