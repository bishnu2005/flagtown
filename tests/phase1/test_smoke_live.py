"""Gate 1 · LIVE smoke test against the real Flagsmith Development environment.

Three fresh identities each get the experiment flag (which records an exposure) and an
`add_to_cart` conversion. Then the buffered events are flushed. Any SDK warning about dropped
or kept events fails the test. The identifiers are appended to docs/gates/phase-1-smoke.json,
so the human check (H1) can match them against the Exposures panel.
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
from datetime import UTC, datetime
from pathlib import Path

import pytest

from flagtown.config import load_settings
from flagtown.flags.gateway import VARIANTS
from flagtown.flags.sdk_gateway import SdkGateway

pytestmark = pytest.mark.live

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = REPO_ROOT / "docs" / "gates" / "phase-1-smoke.json"
TRAITS = [
    {
        "occupation": "student",
        "budget_inr": 35,
        "network": "3g",
        "preferred_language": "hi",
        "population": "synthetic",
        "persona_version": "smoke",
    },
    {
        "occupation": "software_engineer",
        "budget_inr": 120,
        "network": "wifi",
        "preferred_language": "en",
        "population": "synthetic",
        "persona_version": "smoke",
    },
    {
        "occupation": "auto_driver",
        "budget_inr": 40,
        "network": "2g",
        "preferred_language": "en",
        "population": "synthetic",
        "persona_version": "smoke",
    },
]
BASE32 = "abcdefghijklmnopqrstuvwxyz234567"


def test_three_fresh_identities_are_exposed_converted_and_flushed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = load_settings()
    if settings.flagsmith_env_key("development") is None:
        pytest.fail(
            "FLAGSMITH_ENV_KEY_DEVELOPMENT is not set (MT-04): a required live check can't skip"
        )
    run4 = "".join(secrets.choice(BASE32) for _ in range(4))
    identifiers = [f"ft-dev-{run4}-smoke{n}" for n in (1, 2, 3)]
    gateway = SdkGateway("development", settings)
    rows = []

    async def visit_all() -> None:
        try:
            for identifier, traits in zip(identifiers, TRAITS, strict=True):
                assignment = await gateway.get_experiment_flag(identifier, traits)
                assert assignment.in_experiment, (
                    f"{identifier} was not enrolled ({assignment.excluded_reason}): is the "
                    "'Combo-first menu' experiment running in Development?"
                )
                assert assignment.variant in VARIANTS
                await gateway.track_event(identifier, settings.flagsmith_metric_event, value=30)
                rows.append(
                    {
                        "identifier": identifier,
                        "variant": assignment.variant,
                        "variant_key": assignment.variant_key,
                        "experiment_id": assignment.experiment_id,
                        "event": settings.flagsmith_metric_event,
                    }
                )
            await gateway.flush()
        finally:
            await gateway.close()

    with caplog.at_level(logging.DEBUG, logger="flagsmith"):
        asyncio.run(visit_all())

    problems = [
        r.getMessage()
        for r in caplog.records
        if r.name.startswith("flagsmith") and r.levelno >= logging.WARNING
    ]
    assert not problems, f"the SDK reported event problems: {problems}"

    history = json.loads(EVIDENCE.read_text()) if EVIDENCE.exists() else []
    history.append({"at": datetime.now(UTC).isoformat(timespec="seconds"), "visits": rows})
    EVIDENCE.write_text(json.dumps(history, indent=2) + "\n")
    print("\nSmoke identities (check these in the Development experiment's Exposures panel):")
    for row in rows:
        print(f"  {row['identifier']}  →  {row['variant']} (key {row['variant_key']})")
