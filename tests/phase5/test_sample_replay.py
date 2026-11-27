"""Gate 5 · the committed sample run (samples/demo-run) is consistent and replays end to end."""

from __future__ import annotations

import json
from pathlib import Path

from flagtown.core.redact import mask_secrets
from flagtown.sim.replay import load_events

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE = REPO_ROOT / "samples" / "demo-run"
ENVELOPE = {"seq", "type", "run_id", "ts", "citizen_id", "data"}


def sample() -> tuple[dict, list[dict]]:
    meta = json.loads((SAMPLE / "run.json").read_text(encoding="utf-8"))
    return meta, load_events(SAMPLE / "events.jsonl")


def test_sample_files_are_consistent() -> None:
    meta, events = sample()
    assert meta["environment"] == "development" and meta["mode"] == "live"  # a recorded Dev run
    assert meta["status"] == "completed"
    assert {e["run_id"] for e in events} == {meta["run_id"]}
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert all(set(e) == ENVELOPE for e in events)
    assert events[0]["type"] == "run.started" and events[-1]["type"] == "run.completed"
    decided = [e for e in events if e["type"] == "citizen.decided"]
    assert len(decided) == meta["totals"]["decided"]
    assert (
        sum(e["data"]["decision"] == "add_to_cart" for e in decided)
        == meta["totals"]["conversions"]
    )
    for name in ("prompt_sha256", "prompt_render_sha256", "persona_sha256"):
        assert len(meta[name]) == 64, name
    for path in (SAMPLE / "events.jsonl", SAMPLE / "run.json"):
        text = path.read_text(encoding="utf-8")
        assert mask_secrets(text) == text, f"{path.name} contains something key-shaped"
    assert (SAMPLE / "README.md").exists()


def test_sample_replays_end_to_end_over_ws(client) -> None:
    meta, events = sample()
    received = []
    with client.websocket_connect(f"/ws/runs/{meta['run_id']}?replay=true&speed=8") as ws:
        while len(received) < len(events):
            received.append(ws.receive_json())
    assert received == events  # same events, same order, same content
