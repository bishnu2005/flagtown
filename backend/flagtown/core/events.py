"""Run events (the B13 envelope) and the per-run EventBus.

Every event is `{seq, type, run_id, ts, citizen_id, data}`. A run's `RunChannel`:
- gives each event the next `seq` (strictly increasing; emit is synchronous, so concurrent
  citizen tasks can never interleave inside one emit),
- appends it to `runs/<run_id>/events.jsonl` (the recording that replay reads),
- fans it out to WebSocket subscribers through bounded queues (a client that falls too far
  behind gets dropped, so the run never stalls), and
- keeps what a newcomer needs for the `snapshot` event: run info, current stats and the last
  50 decisions.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from flagtown.core.clock import iso_now

RECENT_DECISIONS = 50
QUEUE_LIMIT = 10_000

# Every event type on WS /ws/runs/{run_id} (B13), with what its `data` holds. docs/API.md is
# generated from this table.
EVENT_TYPES: dict[str, str] = {
    "snapshot": "Sent first on connect: `{run, stats, decisions}` (run info, current stats, last 50 decisions)",
    "run.started": "`{environment, population_size, mode, model, prompt_version}` (+ `resumed`, `remaining` on a resume)",
    "citizen.spawned": "`{name, avatar_seed, home_tile, traits_summary: {occupation, age_band, budget_inr, network, preferred_language}}`",
    "citizen.assigned": "`{variant, language, banner_text}`",
    "citizen.thinking": "`{glance_thought}`",
    "citizen.decided": "`{decision, items, cart_value_inr, final_thought, reason_tags, confidence, latency_ms}`",
    "citizen.left": "`{}`",
    "citizen.error": "`{stage, message}`: stage is assign, decide, validate, track or budget",
    "citizen.excluded": "`{reason}`: Flagsmith didn't enrol this identity",
    "stats.updated": "The run's stats (same shape as GET /api/runs/{run_id}/stats, without `flagsmith_result`), about every 2 s",
    "world.flags_changed": "`{festival_banner: {enabled, text}}`",
    "run.completed": "`{totals, status}`: status is completed, stopped or paused",
    "run.failed": "`{message}`",
    "mayor.memo_ready": "`{memo_id}`",
    "proposal.created": "`{proposal}`",
    "proposal.updated": "`{proposal}`",
}


class RunChannel:
    def __init__(self, run_id: str, recording: Path | None = None) -> None:
        self.run_id = run_id
        self.seq = 0
        self.history: list[dict[str, Any]] = []
        self.state: dict[str, Any] = {"run_id": run_id}
        self.stats_provider: Callable[[], dict[str, Any]] | None = None
        self.closed = False
        self._recent: deque[dict[str, Any]] = deque(maxlen=RECENT_DECISIONS)
        self._subscribers: set[asyncio.Queue[dict[str, Any] | None]] = set()
        self._file = recording.open("a", encoding="utf-8") if recording else None

    def emit(
        self, type_: str, data: dict[str, Any] | None = None, citizen_id: str | None = None
    ) -> dict[str, Any]:
        self.seq += 1
        event = {
            "seq": self.seq,
            "type": type_,
            "run_id": self.run_id,
            "ts": iso_now(),
            "citizen_id": citizen_id,
            "data": data or {},
        }
        self.history.append(event)
        if self._file is not None:
            self._file.write(json.dumps(event, ensure_ascii=False) + "\n")
            self._file.flush()
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                self._subscribers.discard(queue)
        return event

    def remember_decision(self, summary: dict[str, Any]) -> None:
        self._recent.append(summary)

    def snapshot_event(self) -> dict[str, Any]:
        stats = self.stats_provider() if self.stats_provider else None
        return {
            "seq": self.seq,
            "type": "snapshot",
            "run_id": self.run_id,
            "ts": iso_now(),
            "citizen_id": None,
            "data": {"run": dict(self.state), "stats": stats, "decisions": list(self._recent)},
        }

    def subscribe(self) -> tuple[asyncio.Queue[dict[str, Any] | None], dict[str, Any]]:
        """A queue of every event after this moment, plus the snapshot of everything before it.

        Both come from the same synchronous step, so nothing can fall between them.
        """
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=QUEUE_LIMIT)
        if self.closed:
            queue.put_nowait(None)
        else:
            self._subscribers.add(queue)
        return queue, self.snapshot_event()

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any] | None]) -> None:
        self._subscribers.discard(queue)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self._file is not None:
            self._file.close()
        for queue in list(self._subscribers):
            with contextlib.suppress(
                asyncio.QueueFull
            ):  # a full queue's client gets dropped anyway
                queue.put_nowait(None)
        self._subscribers.clear()


class EventBus:
    """All run channels in this process, by run id."""

    def __init__(self) -> None:
        self._channels: dict[str, RunChannel] = {}

    def open(self, run_id: str, recording: Path | None) -> RunChannel:
        channel = RunChannel(run_id, recording)
        self._channels[run_id] = channel
        return channel

    def get(self, run_id: str) -> RunChannel | None:
        return self._channels.get(run_id)
