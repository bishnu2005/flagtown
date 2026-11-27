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


def import_sample(
    sample: Path, repo: Any, runs_dir: Path, people: list[Any], scenario: Any
) -> tuple[str, bool]:
    """Load a committed sample into the database and runs/, so it can be briefed and replayed.

    The run row comes from run.json, and each citizen's decision is rebuilt from their events.
    Snapshots are re-rendered from the stored variant, language and banner, which the renderer
    makes deterministic. Token usage isn't in the recording, so it stays empty.
    Returns (run_id, imported). It's False if the run was already there.
    """
    from flagtown.core.ids import citizen_identifier
    from flagtown.flags.gateway import CONTROL_KEY, CONTROL_VALUE
    from flagtown.sim.segments import segments_for
    from flagtown.sim.stats import Outcome
    from flagtown.store.models import RunRow

    meta, _ = _check_recording(sample)
    run_id = meta["run_id"]
    if repo.get_run(run_id) is not None:
        return run_id, False
    persons = {p.citizen_id: p for p in people}
    events = [
        json.loads(line)
        for line in (sample / "events.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    outcomes: dict[str, Outcome] = {}
    for event in events:
        cid, data = event["citizen_id"], event["data"]
        if cid is None or cid not in persons:
            continue
        traits = persons[cid].traits.model_dump()
        outcome = outcomes.setdefault(
            cid,
            Outcome(
                citizen_id=cid,
                identifier=citizen_identifier(meta["environment"], run_id, cid),
                status="error",
                segments=sorted(segments_for(traits)),
                model=meta.get("model"),
                temperature=meta.get("temperature"),
                prompt_version=meta.get("prompt_version"),
                prompt_sha256=meta.get("prompt_sha256"),
            ),
        )
        kind = event["type"]
        if kind == "citizen.excluded":
            outcome.status, outcome.excluded_reason = "excluded", data.get("reason")
        elif kind == "citizen.assigned":
            outcome.variant = data["variant"]
            outcome.variant_key = (
                CONTROL_KEY if data["variant"] == CONTROL_VALUE else data["variant"]
            )
            outcome.language, outcome.banner_text = data.get("language"), data.get("banner_text")
            page = scenario.render(
                data["variant"],
                language=data.get("language") or "en",
                banner_text=data.get("banner_text"),
                network=traits["network"],
            )
            outcome.snapshot_text, outcome.snapshot_sha256 = page.snapshot, page.snapshot_sha256
        elif kind == "citizen.thinking":
            outcome.glance_thought = data.get("glance_thought")
        elif kind == "citizen.decided":
            outcome.status = "decided"
            outcome.decision, outcome.items = data["decision"], list(data.get("items") or [])
            outcome.cart_value_inr = int(data.get("cart_value_inr") or 0)
            outcome.final_thought = data.get("final_thought")
            outcome.reason_tags = list(data.get("reason_tags") or [])
            outcome.confidence, outcome.latency_ms = data.get("confidence"), data.get("latency_ms")
            outcome.tracked = outcome.decision == "add_to_cart"
        elif kind == "citizen.error":
            outcome.error_stage, outcome.error_message = data.get("stage"), data.get("message")
            if data.get("stage") == "track":
                outcome.tracked = False  # the decision stands; the conversion wasn't sent
            else:
                outcome.status = "error"
        elif kind == "citizen.left":
            outcome.created_at = event["ts"]
    repo.create_run(
        RunRow(
            run_id=run_id,
            environment=meta["environment"],
            mode=meta["mode"],
            scenario=meta.get("scenario", "kulhad_corner"),
            status=meta["status"],
            population_size=meta["population_size"],
            model=meta.get("model"),
            temperature=meta.get("temperature"),
            prompt_version=meta.get("prompt_version"),
            prompt_sha256=meta.get("prompt_sha256"),
            persona_sha256=meta["persona_sha256"],
            git_sha=meta.get("git_sha", "unknown"),
            created_at=meta["created_at"],
            started_at=meta.get("started_at"),
            ended_at=meta.get("ended_at"),
            totals_json=json.dumps(meta.get("totals") or {}),
            error=meta.get("error"),
        )
    )
    for outcome in outcomes.values():
        repo.add_outcome(run_id, outcome)
    folder = Path(runs_dir) / run_id
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("events.jsonl", "run.json"):
        shutil.copyfile(sample / name, folder / name)
    return run_id, True
