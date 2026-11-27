#!/bin/sh
# Start a mock run on the local API and watch it stream (Gate 3, H1).
# Needs `make dev` running in another terminal. Usage: scripts/watch_mock_run.sh [citizens]
SIZE="${1:-120}"
RUN_ID=$(curl -s -X POST http://127.0.0.1:8000/api/runs \
  -H 'Content-Type: application/json' \
  -d "{\"environment\":\"development\",\"population_size\":${SIZE},\"mode\":\"mock\"}" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["run_id"])') || exit 1
echo "Watching ${RUN_ID} (Ctrl-C to stop watching; the run keeps going)"
exec websocat "ws://127.0.0.1:8000/ws/runs/${RUN_ID}"
