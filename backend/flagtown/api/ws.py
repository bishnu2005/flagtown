"""WS /ws/runs/{run_id}?replay=false&speed=1 (B13).

- Live run: first a `snapshot` event (run info, current stats, last 50 decisions), then every
  new event as it happens, until the run ends.
- Finished run: the snapshot, then the socket closes.
- `replay=true`: the recording, re-streamed with its original relative timing ÷ speed (0.25–8).
- Unknown run: an `error` message, then close code 4404.
"""

from __future__ import annotations

import contextlib
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from flagtown.core.clock import iso_now
from flagtown.sim.replay import replay_events
from flagtown.sim.runner import RunManager
from flagtown.sim.stats import compute_stats

router = APIRouter()


async def _refuse(ws: WebSocket, run_id: str, code: str, message: str, close_code: int) -> None:
    await ws.send_json(
        {
            "seq": 0,
            "type": "error",
            "run_id": run_id,
            "ts": iso_now(),
            "citizen_id": None,
            "data": {"code": code, "message": message},
        }
    )
    await ws.close(code=close_code)


def snapshot_from_store(manager: RunManager, run_id: str) -> dict[str, Any] | None:
    row = manager.repo.get_run(run_id)
    if row is None:
        return None
    outcomes = manager.repo.outcomes(run_id)
    decided = [o for o in outcomes if o.status == "decided"][-50:]
    return {
        "seq": 0,
        "type": "snapshot",
        "run_id": run_id,
        "ts": iso_now(),
        "citizen_id": None,
        "data": {
            "run": {
                "run_id": row.run_id,
                "scenario": row.scenario,
                "environment": row.environment,
                "mode": row.mode,
                "status": row.status,
                "population_size": row.population_size,
                "model": row.model,
                "prompt_version": row.prompt_version,
                "created_at": row.created_at,
                "started_at": row.started_at,
                "ended_at": row.ended_at,
            },
            "stats": compute_stats(
                outcomes, variants=manager.scenario_for(run_id).variants, budgets=manager.budgets
            ),
            "decisions": [
                {
                    "citizen_id": o.citizen_id,
                    "variant": o.variant,
                    "decision": o.decision,
                    "items": o.items,
                    "cart_value_inr": o.cart_value_inr,
                    "final_thought": o.final_thought,
                    "reason_tags": o.reason_tags,
                    "confidence": o.confidence,
                    "latency_ms": o.latency_ms,
                }
                for o in decided
            ],
        },
    }


@router.websocket("/ws/runs/{run_id}")
async def run_stream(
    websocket: WebSocket, run_id: str, replay: bool = False, speed: float = 1.0
) -> None:
    manager: RunManager = websocket.app.state.runs
    await websocket.accept()
    try:
        if replay:
            path = manager.replay_path(run_id)  # runs/ first, then the committed samples/
            if not path.exists():
                await _refuse(
                    websocket, run_id, "run_not_found", f"No recording for {run_id}.", 4404
                )
                return
            try:
                async for event in replay_events(path, speed):
                    await websocket.send_json(event)
            except ValueError as exc:
                await _refuse(websocket, run_id, "bad_request", str(exc), 4400)
                return
            await websocket.close()
            return

        channel = manager.bus.get(run_id)
        if channel is None:
            snapshot = snapshot_from_store(manager, run_id)
            if snapshot is None:
                await _refuse(websocket, run_id, "run_not_found", f"No run {run_id}.", 4404)
                return
            await websocket.send_json(snapshot)
            await websocket.close()
            return

        queue, snapshot = channel.subscribe()
        try:
            await websocket.send_json(snapshot)
            while (event := await queue.get()) is not None:
                await websocket.send_json(event)
            await websocket.close()
        finally:
            channel.unsubscribe(queue)
    except WebSocketDisconnect:
        return
    except RuntimeError:  # the client left while we were sending
        with contextlib.suppress(Exception):
            await websocket.close()
