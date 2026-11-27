# Sample run `run_20261127-1615_dev_6tlh`

A recorded FlagTown run, committed so anyone can replay it with no keys, no tokens and no
Flagsmith account. It was exported with `flagtown export-sample run_20261127-1615_dev_6tlh`.

| | |
|---|---|
| Environment | development |
| Mode | live (real Flagsmith + LLM) |
| Model · prompt | `qwen/qwen3.8-27b` · `citizen-v1` (sha256 `a05394e17e49…`) |
| Citizens | 20 · decided 20 · add_to_cart 15 · errors 0 · excluded 0 |
| Banner flips during the run | 0 |
| Recorded (UTC) | 2026-11-27T16:15:52.235066Z → 2026-11-27T16:17:55.936461Z |
| Events | 164 |

Replay it over the WebSocket with the server running (`make dev`):

```bash
websocat "ws://127.0.0.1:8000/ws/runs/run_20261127-1615_dev_6tlh?replay=true&speed=4"
```

Or in the terminal: `uv run flagtown replay run_20261127-1615_dev_6tlh --speed 4`.

- `events.jsonl`: every event in order, in the B13 envelope (`{seq, type, run_id, ts, citizen_id, data}`).
- `run.json`: config, model, prompt and persona hashes, git sha, world-flag changes and totals.

These numbers are the local mirror for one small run. The official result for an experiment
comes from Flagsmith.
