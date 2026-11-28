"""Plain run names for people: "Run 3" instead of run_20261128-0445_dev_xgsm.

- Live runs are numbered in the order they were created in this database: Run 1, Run 2, …
- Mock runs are numbered separately: Test run 1, … (the UI never lists them).
- Committed recordings are named after their folder: "Recording: demo run".

The run id stays the real key everywhere that matters (Flagsmith identifiers, files, the API).
A name is only a label, and it's only stable within one machine's database.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from flagtown.sim.replay import committed_samples

ALL_RUNS = 100_000


def sample_names() -> dict[str, str]:
    """run_id → "Recording: <folder in words>" for every committed recording."""
    return {
        meta["run_id"]: "Recording: " + re.sub(r"[-_]+", " ", folder.name)
        for folder, meta in committed_samples()
    }


def run_names(rows: Iterable[Any], samples: dict[str, str] | None = None) -> dict[str, str]:
    samples = sample_names() if samples is None else samples
    names: dict[str, str] = {}
    counts = {"live": 0, "mock": 0}
    for row in sorted(rows, key=lambda r: (r.created_at, r.run_id)):
        if row.run_id in samples:
            names[row.run_id] = samples[row.run_id]
            continue
        kind = "mock" if row.mode == "mock" else "live"
        counts[kind] += 1
        names[row.run_id] = f"Run {counts[kind]}" if kind == "live" else f"Test run {counts[kind]}"
    return names


def resolve_run(ref: str, rows: list[Any], samples: dict[str, str] | None = None) -> str | None:
    """A run id from what a person types: the id itself, "3", "run 3", "test run 2" or "latest"."""
    text = ref.strip()
    if any(row.run_id == text for row in rows):
        return text
    names = run_names(rows, samples)
    lowered = re.sub(r"\s+", " ", text.lower())
    if lowered == "latest":
        live = [r for r in rows if r.mode != "mock" and not names[r.run_id].startswith("Recording")]
        return max(live, key=lambda r: (r.created_at, r.run_id)).run_id if live else None
    match = re.fullmatch(r"(?:run ?)?(\d+)", lowered)
    wanted = f"Run {match.group(1)}" if match else None
    match = re.fullmatch(r"test ?run ?(\d+)", lowered)
    wanted = f"Test run {match.group(1)}" if match else wanted
    wanted = wanted or text
    return next((run_id for run_id, name in names.items() if name.lower() == wanted.lower()), None)
