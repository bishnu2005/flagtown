"""Which Flagsmith experiment a scenario's runs belong to (D-040).

An ended experiment is never restarted: its identities belong to the runs that already used it.
So a new official run gets a new experiment on the same flag ("Combo-first menu #2"), each live
run records the experiment its citizens entered, and its official result is read from exactly
that one.
"""

from __future__ import annotations

import re
from typing import Any

FINISHED = frozenset({"ended", "completed", "finished", "stopped", "archived"})


def _flag_of(experiment: dict[str, Any]) -> str | None:
    feature = experiment.get("feature")
    return feature.get("name") if isinstance(feature, dict) else None


def in_series(experiment: dict[str, Any], flag: str, name: str) -> bool:
    """On this flag; or, when the listing doesn't say which flag, this name or "<name> #n"."""
    on = _flag_of(experiment)
    if on is not None:
        return on == flag
    title = experiment.get("name") or ""
    return title == name or bool(re.fullmatch(re.escape(name) + r" #\d+", title))


def is_finished(experiment: dict[str, Any]) -> bool:
    return bool(experiment.get("ended_at")) or experiment.get("status") in FINISHED


def series(experiments: list[dict[str, Any]], flag: str, name: str) -> list[dict[str, Any]]:
    return sorted(
        (e for e in experiments if in_series(e, flag, name)), key=lambda e: e.get("id") or 0
    )


def open_experiment(
    experiments: list[dict[str, Any]], flag: str, name: str
) -> dict[str, Any] | None:
    """The newest experiment on the flag that hasn't ended, or None."""
    still_open = [e for e in series(experiments, flag, name) if not is_finished(e)]
    return still_open[-1] if still_open else None


def latest_experiment(
    experiments: list[dict[str, Any]], flag: str, name: str
) -> dict[str, Any] | None:
    found = series(experiments, flag, name)
    return found[-1] if found else None


def next_name(experiments: list[dict[str, Any]], flag: str, name: str) -> str:
    """The pack's name for the first experiment, then "<name> #2", "<name> #3", …"""
    count = len(series(experiments, flag, name))
    return name if count == 0 else f"{name} #{count + 1}"
