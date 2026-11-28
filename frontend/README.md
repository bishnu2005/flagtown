# FlagTown town UI

A pixel-art view of a FlagTown run. Citizens walk from their homes to the stall in the plaza, read
the menu Flagsmith assigned them (each carries a small flag in their variant's colour), decide, and
say why in a speech bubble. Beside the town: the decisions as they come in, the results, and the
Mayor's memo with its proposals.

It is React 18 + TypeScript, built with Vite, drawn on a plain 2D canvas. Every number and every
word comes from the FlagTown API (`../docs/API.md`): nothing is generated or filled in by the UI.

## Run it

```bash
make ui-setup
```

```bash
make ui
```

```bash
make dev
```

Then open `127.0.0.1:8000/town/` in a browser. The API serves the built UI itself, so there is one
server and no CORS.

For hot reload while editing, keep `make dev` running and start `make ui-dev`; it serves the UI on
`127.0.0.1:5173` and forwards `/api` and `/ws` to the API.

## What it shows

| Part | Where the data comes from |
|---|---|
| Run picker | `GET /api/runs` (your live runs, by name: Run 1, Run 2, …; mock runs are never listed) and `GET /api/samples` (recordings that ship with FlagTown) |
| Town | The run's WebSocket events: `citizen.spawned` puts a citizen at their real home tile, `citizen.assigned` gives them their variant's flag, `citizen.decided` their bubble and icon |
| Decisions | `citizen.decided`, `citizen.error` and `citizen.excluded` events, or `GET /api/runs/{run_id}/decisions` for a finished run. Errors and exclusions are shown as such, never as decisions |
| Citizen panel | `GET /api/runs/{run_id}/decisions/{citizen_id}`: the persona, the exact page text the citizen read, their decision and reasons |
| Results | `stats.updated` events or `GET /api/runs/{run_id}/stats`: the local mirror per variant (fewer than 10 visitors reads "too few", as in the Mayor's memo), reasons, the `felt_pushy` guardrail, and Flagsmith's official result once recorded |
| Experiment | `GET /api/config?scenario=`: name, hypothesis, flag, metric and variants of the run's own scenario pack |
| Mayor | `POST /api/mayor/brief/{run_id}` and `GET /api/mayor/memos`: the report; every open suggestion with approval (the server says what must be typed to confirm), preview, run, and the history |

Live runs started from the UI always run in Development. The official Production run is started
from the CLI after pre-registration (see `../docs/EXPERIMENT.md`).

Any scenario pack works: variant names, colours, the stall's name and the experiment text all come
from the API, and a test checks that the UI's code names no scenario's variants, items or flags.

## Check it

```bash
make ui-check
```

This runs the TypeScript compiler and the Vitest tests. The tests replay the committed recording
in `../samples/demo-run/`, walk every real home in `../data/personas.v2.json` to the stall, and
parse a real Mayor memo. Gate 9 (`make gate P=9`) runs them too, along with checks that every
endpoint the UI calls exists and that the built UI is served at `/town/`.
