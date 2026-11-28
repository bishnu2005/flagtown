"""Replay a recorded run (B12): re-stream `events.jsonl` with its relative timing ÷ speed.

It only reads the file. It never calls Flagsmith or the LLM, so a demo or a judge can watch a
run again for free and see exactly what happened. Each event is scheduled against the replay
start (not after the previous sleep), so timing errors don't add up.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from flagtown.core.clock import parse_iso

SPEED_MIN, SPEED_MAX = 0.25, 8.0
SAMPLES_DIR = Path(__file__).resolve().parents[3] / "samples"  # committed recordings (B6)


def committed_samples(samples_dir: Path = SAMPLES_DIR) -> list[tuple[Path, dict[str, Any]]]:
    """(folder, run.json) for every committed folder with both a run.json and an events.jsonl."""
    if not samples_dir.is_dir():
        return []
    found = []
    for meta_path in sorted(samples_dir.glob("*/run.json")):
        if not (meta_path.parent / "events.jsonl").is_file():
            continue
        try:
            found.append((meta_path.parent, json.loads(meta_path.read_text(encoding="utf-8"))))
        except (ValueError, OSError):
            continue
    return found


def find_recording(runs_dir: Path, run_id: str, samples_dir: Path = SAMPLES_DIR) -> Path:
    """runs/<run_id>/events.jsonl, else a committed sample with that run_id (fresh clones)."""
    path = Path(runs_dir) / run_id / "events.jsonl"
    if path.exists() or not samples_dir.is_dir():
        return path
    for meta_path in sorted(samples_dir.glob("*/run.json")):
        try:
            if json.loads(meta_path.read_text(encoding="utf-8")).get("run_id") == run_id:
                return meta_path.parent / "events.jsonl"
        except (ValueError, OSError):
            continue
    return path


def load_events(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


async def replay_events(path: Path, speed: float = 1.0) -> AsyncIterator[dict[str, Any]]:
    if not SPEED_MIN <= speed <= SPEED_MAX:
        raise ValueError(f"speed must be between {SPEED_MIN} and {SPEED_MAX}, got {speed}")
    events = load_events(path)
    if not events:
        return
    loop = asyncio.get_running_loop()
    t0 = parse_iso(events[0]["ts"])
    start = loop.time()
    for event in events:
        target = start + (parse_iso(event["ts"]) - t0).total_seconds() / speed
        delay = target - loop.time()
        if delay > 0:
            await asyncio.sleep(delay)
        yield event
