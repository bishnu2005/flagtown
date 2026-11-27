"""`flagtown export-sample`: copy a finished recording into samples/ so it can be committed (B6).

The recording is checked before anything is written:
- the run is finished (completed or stopped);
- every line of events.jsonl is a B13 envelope for that run, with seq strictly increasing;
- nothing in it looks like a key.
An existing sample is replaced only with `--force`.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from flagtown.core.errors import FlagTownError
from flagtown.core.redact import mask_secrets

ENVELOPE = {"seq", "type", "run_id", "ts", "citizen_id", "data"}
FINISHED = ("completed", "stopped")


@dataclass(frozen=True)
class ExportResult:
    run_id: str
    events: int
    dest: Path


def _check_recording(source: Path) -> tuple[dict[str, Any], int]:
    events_path, meta_path = source / "events.jsonl", source / "run.json"
    if not events_path.exists() or not meta_path.exists():
        raise FlagTownError(
            f"No recording at {source} (needs events.jsonl and run.json).",
            code="no_recording",
            status_code=404,
        )
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    run_id, status = meta.get("run_id"), meta.get("status")
    if status not in FINISHED:
        raise FlagTownError(
            f"{run_id} is {status}; only completed or stopped runs can be exported.",
            code="run_not_finished",
            status_code=409,
        )
    last_seq = 0
    count = 0
    for number, line in enumerate(events_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            raise FlagTownError(
                f"events.jsonl line {number} isn't JSON ({exc.msg}).", code="bad_recording"
            ) from None
        if set(event) != ENVELOPE or event["run_id"] != run_id or event["seq"] <= last_seq:
            raise FlagTownError(
                f"events.jsonl line {number} isn't a valid event of {run_id}.",
                code="bad_recording",
            )
        last_seq, count = event["seq"], count + 1
    for path in (events_path, meta_path):
        text = path.read_text(encoding="utf-8")
        if mask_secrets(text) != text:
            raise FlagTownError(
                f"{path.name} contains something that looks like a key; not exporting it.",
                code="secret_in_recording",
            )
    return meta, count


def _readme(meta: dict[str, Any], count: int) -> str:
    totals = meta.get("totals") or {}
    run_id = meta["run_id"]
    mode = "live (real Flagsmith + LLM)" if meta.get("mode") == "live" else "mock (offline)"
    prompt = meta.get("prompt_sha256") or ""
    changes = len((meta.get("world") or {}).get("changes", []))
    return f"""# Sample run `{run_id}`

A recorded FlagTown run, committed so anyone can replay it with no keys, no tokens and no
Flagsmith account. It was exported with `flagtown export-sample {run_id}`.

| | |
|---|---|
| Environment | {meta.get("environment")} |
| Mode | {mode} |
| Model · prompt | `{meta.get("model")}` · `{meta.get("prompt_version")}` (sha256 `{prompt[:12]}…`) |
| Citizens | {totals.get("citizens", "?")} · decided {totals.get("decided", "?")} · add_to_cart {totals.get("conversions", "?")} · errors {totals.get("errors", "?")} · excluded {totals.get("excluded", "?")} |
| Banner flips during the run | {changes} |
| Recorded (UTC) | {meta.get("started_at")} → {meta.get("ended_at")} |
| Events | {count} |

Replay it over the WebSocket with the server running (`make dev`):

```bash
websocat "ws://127.0.0.1:8000/ws/runs/{run_id}?replay=true&speed=4"
```

Or in the terminal: `uv run flagtown replay {run_id} --speed 4`.

- `events.jsonl`: every event in order, in the B13 envelope (`{{seq, type, run_id, ts, citizen_id, data}}`).
- `run.json`: config, model, prompt and persona hashes, git sha, world-flag changes and totals.

These numbers are the local mirror for one small run. The official result for an experiment
comes from Flagsmith.
"""


def export_sample(source: Path, dest: Path, *, force: bool = False) -> ExportResult:
    meta, count = _check_recording(source)
    if dest.exists() and any(dest.iterdir()) and not force:
        raise FlagTownError(
            f"{dest} already has a sample; pass --force to replace it.",
            code="sample_exists",
            status_code=409,
        )
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("events.jsonl", "run.json"):
        shutil.copyfile(source / name, dest / name)
    (dest / "README.md").write_text(_readme(meta, count), encoding="utf-8")
    return ExportResult(meta["run_id"], count, dest)
