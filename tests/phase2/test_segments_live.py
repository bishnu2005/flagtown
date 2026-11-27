"""Gate 2 · LIVE: our segment mirror matches Flagsmith's own engine for 9 identities (Development).

Membership comes from Flagsmith's engine over the Development environment document (D-014).
Six hand-made boundary cases and three real citizens from data/personas.v2.json.
No exposures or events are recorded.
"""

from __future__ import annotations

import pytest

from flagtown.config import load_settings
from flagtown.flags.sdk_gateway import identity_segment_names
from flagtown.personas.generator import load_personas
from flagtown.sim.segments import SEGMENTS, segments_for

pytestmark = pytest.mark.live

BOUNDARIES = [
    {"occupation": "student", "budget_inr": 40, "network": "3g", "preferred_language": "hi"},
    {"occupation": "student", "budget_inr": 41, "network": "4g", "preferred_language": "en"},
    {"occupation": "teacher", "budget_inr": 20, "network": "2g", "preferred_language": "en"},
    {"occupation": "student", "budget_inr": 10, "network": "wifi", "preferred_language": "en"},
    {"occupation": "nurse", "budget_inr": 90, "network": "wifi", "preferred_language": "hi"},
    {"occupation": "Student", "budget_inr": 30, "network": "3G", "preferred_language": "HI"},
]


def test_local_mirror_matches_flagsmith_for_9_identities() -> None:
    settings = load_settings()
    if settings.flagsmith_env_key("development") is None:
        pytest.fail("FLAGSMITH_ENV_KEY_DEVELOPMENT is not set (MT-04)")
    people = load_personas()
    real = [p for p in people if segments_for(p.traits.model_dump())][:2] + [
        next(p for p in people if not segments_for(p.traits.model_dump()))
    ]
    cases = [(f"ft-seg-boundary{i}", t) for i, t in enumerate(BOUNDARIES)] + [
        (f"ft-seg-{p.citizen_id}", p.traits.model_dump()) for p in real
    ]
    assert len(cases) == 9
    found = identity_segment_names("development", settings, cases)
    for (identifier, traits), names in zip(cases, found, strict=True):
        assert names & set(SEGMENTS) == segments_for(traits), (identifier, traits, names)
