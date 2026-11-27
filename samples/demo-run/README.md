# Sample run `run_20261127-1738_dev_txbl`

A recorded FlagTown run, committed so anyone can replay it with no keys, no tokens and no
Flagsmith account. It was exported with `flagtown export-sample run_20261127-1738_dev_txbl`.

| | |
|---|---|
| Environment | development |
| Mode | live (real Flagsmith + LLM) |
| Model · prompt | `qwen/qwen3.8-27b` · `citizen-v2` (sha256 `6318c5796640…`) |
| Citizens | 40 · decided 40 · add_to_cart 23 · errors 0 · excluded 0 |
| Banner flips during the run | 0 |
| Recorded (UTC) | 2026-11-27T17:38:48.747417Z → 2026-11-27T17:43:52.877886Z |
| Events | 354 |

Replay it over the WebSocket with the server running (`make dev`):

```bash
websocat "ws://127.0.0.1:8000/ws/runs/run_20261127-1738_dev_txbl?replay=true&speed=4"
```

Or in the terminal: `uv run flagtown replay run_20261127-1738_dev_txbl --speed 4`.

- `events.jsonl`: every event in order, in the B13 envelope (`{seq, type, run_id, ts, citizen_id, data}`).
- `run.json`: config, model, prompt and persona hashes, git sha, world-flag changes and totals.

These numbers are the local mirror for one small run. The official result for an experiment
comes from Flagsmith.
