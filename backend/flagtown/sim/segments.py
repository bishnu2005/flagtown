"""Local mirror of the Flagsmith segments (B8). Computed from traits, never stored.

The rules match the ones `flagtown provision` creates in Flagsmith. They're exact and
case-sensitive like Flagsmith's operators, and the Phase 2 live gate checks them against
Flagsmith's own engine.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

SEGMENTS: tuple[str, ...] = ("budget_students", "slow_network", "hindi_readers")


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def segments_for(traits: Mapping[str, Any]) -> set[str]:
    found: set[str] = set()
    budget = _number(traits.get("budget_inr"))
    if traits.get("occupation") == "student" and budget is not None and budget <= 40:
        found.add("budget_students")
    if traits.get("network") in ("2g", "3g"):
        found.add("slow_network")
    if traits.get("preferred_language") == "hi":
        found.add("hindi_readers")
    return found
