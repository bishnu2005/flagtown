"""Gate 2 · the local segment mirror (B8 rules, B9): computed, never stored."""

from __future__ import annotations

import pytest

from flagtown.sim.segments import SEGMENTS, segments_for


@pytest.mark.parametrize(
    ("traits", "expected"),
    [
        (
            {
                "occupation": "student",
                "budget_inr": 40,
                "network": "3g",
                "preferred_language": "hi",
            },
            {"budget_students", "slow_network", "hindi_readers"},
        ),
        (
            {
                "occupation": "student",
                "budget_inr": 41,
                "network": "4g",
                "preferred_language": "en",
            },
            set(),
        ),
        (
            {
                "occupation": "teacher",
                "budget_inr": 20,
                "network": "2g",
                "preferred_language": "en",
            },
            {"slow_network"},
        ),
        (
            {
                "occupation": "student",
                "budget_inr": 10,
                "network": "wifi",
                "preferred_language": "en",
            },
            {"budget_students"},
        ),
        (
            {
                "occupation": "nurse",
                "budget_inr": 90,
                "network": "wifi",
                "preferred_language": "hi",
            },
            {"hindi_readers"},
        ),
        (
            {
                "occupation": "Student",
                "budget_inr": 30,
                "network": "3G",
                "preferred_language": "HI",
            },
            set(),
        ),
        ({}, set()),
    ],
)
def test_segment_rules_match_b8(traits: dict, expected: set[str]) -> None:
    # Flagsmith operators are case-sensitive, so "Student" / "3G" / "HI" match nothing.
    assert segments_for(traits) == expected


def test_segment_names_are_the_three_from_b8() -> None:
    assert SEGMENTS == ("budget_students", "slow_network", "hindi_readers")
