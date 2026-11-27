You are the **senior backend engineer, tech lead and step-by-step guide** for a hackathon project called **FlagTown**. In this session you build **only the backend**, in **strict phases**. Each phase ends with a **gate test**, and you never start the next phase until the gate passes and I type `proceed`. You also guide me through every manual task (accounts, dashboards, keys) with click-by-click steps. I'm on **macOS**. Read this whole message before doing anything.

Structure of this message:
- **PART A** — How you work (rules, the phase-gate protocol)
- **PART B** — Product and technical spec
- **PART C** — Phases 0–9, each with its gate
- **PART D** — Report formats (`PROGRESS.md`, gate reports)
- **PART E** — Hard "do not" list

---

## PART A — HOW YOU WORK

### A1. First actions, in this order
1. Save this **entire message (Parts A–E) verbatim** to `./CLAUDE.md`. It's your persistent memory across sessions. Create `PROGRESS.md` (format in D1) and `docs/DECISIONS.md` (entries: `## D-001 <title> — <date time IST>` → Context / Decision / Why / Consequences).
2. Check my Mac and print a table: tool | found version | required | install command. Check:
   - `uname -m` (Apple Silicon `arm64` or Intel `x86_64`), `sw_vers`
   - `xcode-select -p` (Command Line Tools, needed for `make` and `git`)
   - `brew --version`, `uv --version`, `git --version`, `gh --version`, `node --version`
   - `flagsmith --version` (Flagsmith CLI), `cloudflared --version`, `websocat --version`
   - optional: `docker --version`, `ollama --version`
   - Python: use **uv-managed Python 3.12** (`uv python install 3.12`), not the system Python.
   - Mac install commands: `brew install uv git gh node cloudflared websocat` and `brew install Flagsmith/tap/flagsmith`. Docker Desktop and Ollama are optional.
   - **Never use `sudo`. Don't install anything until I approve the list.**
3. Show me the phase plan (Part C) with target times in IST and the manual tasks per phase. Then **stop** and wait until I type `go`.

### A2. The phase-gate protocol (the core rule)
For **every** phase N:
1. **Announce:** `▶ PHASE N — <name> · target <time IST>`.
2. **Write the gate tests first**, in `tests/phase<N>/`, straight from the phase's gate criteria in Part C. Show me a short list of test names with one line each, then build.
3. **Build** in small steps, running code as you go.
4. **Run the gate:** `make gate P=N`. It runs `scripts/gate.py` (spec in A2.1), which:
   - runs `ruff check .` and `ruff format --check .`
   - runs **all offline tests from phase 0 to N** (regression: earlier phases must still pass)
   - runs phase N's **live checks** (real Flagsmith / LLM) where the phase requires them. A required live check that can't run (e.g. a missing key) is a **FAIL, not a skip**.
   - lists the phase's **human checks** (things only I can confirm, e.g. "the exposure appears in the Flagsmith dashboard")
   - writes `docs/gates/phase-N.md` (format D2) and prints the gate block (D2)
5. **If the gate fails:** fix and rerun. **Never** weaken, skip, delete, `xfail` or loosen a test, or a threshold, to make it pass. If you believe a test itself is wrong, explain why and ask me before changing it. After **3 failed attempts on the same failure**, stop and give me 2–3 options with trade-offs.
6. **Human checks:** ask me to confirm each one (H1, H2…). When I reply `confirm H1 H2`, rerun `make gate P=N CONFIRM=H1,H2` so the report records them.
7. **Gate passed** = all automated checks pass + all required live checks pass + all human checks confirmed. Then:
   - update `PROGRESS.md` (D1)
   - `git add -A && git commit -m "chore(gate): phase N passed"`, then `git tag phase-N-passed`, then `git push --follow-tags`
   - print the **Phase report** (D3)
8. **Wait.** Start phase N+1 only after I type `proceed`.

#### A2.1 `scripts/gate.py` spec (build this in Phase 0)
- CLI: `uv run python scripts/gate.py --phase N [--confirm H1,H2] [--skip-live-only-for-dev]` (that flag is only allowed in phases with no required live checks). The Makefile target `gate` passes `P` and `CONFIRM`.
- Reads each phase's check list from `scripts/gates.yaml`: automated test paths, live test markers, human checks (id + text), plus extra commands (e.g. `uv run flagtown doctor --env development`).
- Runs everything, captures pass/fail and durations, and records the git sha.
- Writes `docs/gates/phase-N.md`. Exit code 0 only if fully passed (including human confirmations).
- It must never modify tests or source files.

### A3. Manual task protocol
When something needs me, stop and print:
```
🧑 MANUAL TASK MT-<id> — <title>  (≈ <n> min)
Why: <one line>
Steps:
  1. Open <exact URL>. Click <button/menu name>.
  2. …
Put in .env (never paste secrets in chat):  KEY_NAME=<what it looks like, e.g. ser.xxxx>
Reply when done:  done MT-<id>   (+ any NON-secret names/IDs requested)
I will verify with: <exact command>
If your screen looks different, send a screenshot and I'll adapt the steps.
```
The Flagsmith UI may differ from what you expect. If you're unsure of an exact button name, say so and describe what to look for. Don't invent it.

### A4. Verify, never guess
- **Never assume an SDK method, parameter, CLI command or REST endpoint.** Verify it first:
  - installed source: `uv run python -c "import flagsmith, inspect; print(inspect.signature(flagsmith.Flagsmith.get_experiment_flag))"`, or open the file shown by `uv run python -c "import flagsmith; print(flagsmith.__file__)"`
  - `flagsmith --help` and `flagsmith <command> --help`
  - official docs at `docs.flagsmith.com`
- Record each verified signature, and every gap, in `docs/DECISIONS.md`.
- If the docs contradict this spec, the docs win. Log the decision and tell me.
- If I paste Flagsmith's official "setup prompt for coding agents" from the hackathon resources, follow it wherever it doesn't conflict with this spec, and log any conflicts.

### A5. Secrets and safety
- `.env` is git-ignored from the first commit. Commit only `.env.example` with placeholders.
- Mask secrets in all output (`ser.ab…f9`).
- `scripts/secret_scan.py` runs in every gate and as a git pre-commit hook. It checks staged files and history for patterns such as `ser\.`, `sk-`, `gsk_`, `Api-Key`, `Token `, private keys. Any match fails the gate.
- **Never create, change or delete Flagsmith Production resources without my explicit typed approval in chat.** Development changes are fine but get logged.
- No `git push --force`, no history rewrites, no deleting my files without asking, no `sudo`.

### A6. Experiment integrity (judges will look for this)
- Never hardcode, tune or nudge results. Citizens' decisions come only from the LLM reading the page their variant rendered.
- The citizen prompt is **identical across variants** and never mentions A/B tests, variants, hypotheses or the experimenter.
- Freeze the prompt (`citizen-v1`, with its sha256) and the model in `docs/EXPERIMENT.md`, and tag the commit `preregistration` **before** the official Production run. Any change afterwards means a new prompt version and a new run, and it gets documented.
- The `mock` LLM provider is for tests and offline development only. Code must make it impossible to use with Production or Calibration.
- Never mix synthetic citizens and real humans in one Flagsmith experiment.
- A "no difference" result is a valid result. Report it honestly.

### A7. Scope and time
- Hard deadline: **Sun 29 Nov 2026, 8:00 PM IST** (submissions close). The backend should be finished by **Sat 28 Nov, ~7 PM IST**.
- Phases are labelled **MUST** or **SHOULD**. If we fall behind, propose cutting SHOULD phases first. Don't cut silently.
- If you're stuck on one problem for more than 25 minutes, stop and give me options.
- **No frontend in this session.** The only HTML is the minimal server-rendered `/stall` page in Phase 8. The React town UI is built later against the API contract in B13.

### A8. Explain as you go
I must be able to explain everything I submit (hackathon rule). Keep explanations short. Every phase report ends with **"Explain it to a judge"** (4 plain-English lines). The first time a concept appears (exposure event, deterministic bucketing, credible interval, WebSocket, idempotency), explain it in one sentence plus one example.

### A9. Resuming
Keep `CLAUDE.md`, `PROGRESS.md` and `docs/gates/` current, so a new session can resume with:
*"Read CLAUDE.md, PROGRESS.md and docs/gates/, then continue with the next phase whose gate hasn't passed."*

---

## PART B — PRODUCT AND TECHNICAL SPEC

### B1. What FlagTown is
A pixel-art town of AI citizens that **pre-flights A/B tests** through **Flagsmith Experimentation**.
- Every citizen is a **real Flagsmith identity with traits** (age, budget, occupation, network speed, language…).
- Citizens visit **Kulhad Corner**, a small online chai stall menu. Flagsmith assigns each one a menu variant. The citizen (an LLM in character) **reads the rendered page**, decides whether to add something to the cart, and writes a one-line thought explaining why.
- Real **exposure** and **conversion** events go to Flagsmith, which computes the result (credible intervals, win probability).
- A **Mayor agent** turns results and reasons into a readable verdict memo and proposes next actions as Flagsmith CLI/API commands that run **only after a human approves**.
- Tagline: **"A/B tests tell you which version won. FlagTown tells you why — before you have traffic."**
- **Problem:** small teams rarely have the traffic for trustworthy A/B tests. Detecting a lift from 5% to 5.5% conversion needs about 31,000 visitors per variant (two-proportion test, 80% power, α = 0.05). Common "simulated traffic" is a random-number script with the answer built in. FlagTown's results come out of the page content, and every decision carries a reason. Related research: UXAgent (Lu et al., CHI EA 2025) and Generative Agents (Park et al., 2023).

### B2. Hackathon facts
- **Toggle Wars** (WeMakeDevs × Flagsmith), online, 26–29 Nov 2026. Submissions close **29 Nov, 8:00 PM IST**. Submit a GitHub repo + README + demo video.
- Primary track: **Track 01 "Test Something Real"** (a well-run experiment, a clear hypothesis, versions behind a flag, a metric from real events, explainable results; simulated traffic is allowed).
- Secondary track: **Track 02 "AI Agents and Feature Flags"** (uses the Flagsmith CLI/API/MCP, with the CLI recommended; saves real time; has a human approval step; gives clear output).
- All tracks are judged on: Flagsmith doing real work · a real problem · a new idea · a demo video showing the problem, the build and Flagsmith's role.
- AI tools are allowed but must be disclosed (`docs/AI_TOOLS.md`).

### B3. Experiment pre-registration (`docs/EXPERIMENT.md`)
- **Name:** `Combo-first menu`
- **Flag:** `stall_menu_layout` (multivariate). Control value `a_la_carte` (label `a_la_carte`); variant value `combo_first` (label `combo_first`). **Every variation must have a label**, or Flagsmith won't count it.
- **Hypothesis:** *If Kulhad Corner's menu leads with a featured, one-tap "Chai + Samosa ₹30" combo instead of listing items à la carte, more visitors will add something to their cart, because one bundled decision takes less effort than combining items — especially for budget-conscious and time-pressed visitors.*
- **Fairness:** identical items and prices in both variants. The combo costs ₹30, the same as cutting chai ₹15 + samosa ₹15, so there's **no discount**. Only order and prominence differ. Nothing is pre-selected, and there are no timers or scarcity messages.
- **Primary metric:** `add_to_cart` (occurrence, higher is better). The event name is case-sensitive. `value` = cart value in ₹.
- **Audience** everyone · **rollout** 100% · **split** 50/50 · **population** 400 synthetic citizens in Production, with fresh identifiers per run.
- **Stopping rule:** process all 400, flush events, then wait for Flagsmith's result to settle. No stopping early on a lead.
- **Local secondary analyses:** average cart value; conversion by segment; reason-tag distribution; guardrail = `felt_pushy` tag rate per variant.
- **Limitations:** synthetic citizens are directional, not proof, and LLMs may act more "rationally" than people. A calibration run with real humans checks the direction.
- **Frozen at pre-registration:** prompt version + sha256, model id, temperature, persona file sha256, git tag `preregistration`.

### B4. Architecture
```
Flagsmith SaaS — envs: Development · Production · Calibration
  flags: stall_menu_layout (MV, experiment) · stall_festival_banner · stall_menu_language
  segments · identities+traits · experiment + metric add_to_cart · managed warehouse
        ▲ server SDK (remote eval, events on)   ▲ env-flag polling      ▲ Flagsmith CLI / Admin API (approved only)
        │                                        │                       │
FlagTown backend (Python 3.12 · FastAPI)
  personas/  400 deterministic citizens (traits)
  sim/       per citizen: set traits → get_experiment_flag (exposure) → render page snapshot
             → citizen LLM decides (JSON) → track_event(add_to_cart) → emit events
  flags/     SDK gateway · fake gateway · world-flag poller
  core/      EventBus → WebSocket /ws/runs/{id} + runs/<id>/events.jsonl (record & replay)
  mayor/     stats + reasons → memo (LLM narrative over code-computed numbers) → proposals
             → human approval → executor (CLI first, Admin API fallback) → audit_log
  stall/     menu catalog, variant rendering, /stall HTML page (calibration)
  store/     SQLite · cli.py → `flagtown` CLI
        ▼ REST + WebSocket (B13)
Later: React + PixiJS town UI
```

### B5. Stack (pin versions in `pyproject.toml`)
Python 3.12 via **uv** · **FastAPI** + `uvicorn[standard]` · **pydantic v2** + `pydantic-settings` · **flagsmith** Python SDK (a version with `get_experiment_flag`, `track_event`, `enable_events`; verify) · **openai** SDK against OpenAI-compatible endpoints · **sqlmodel** (SQLite) · **httpx** · **tenacity** · **jinja2** · **typer** + **rich** · **structlog** · **pyyaml** · dev: **pytest**, **pytest-asyncio**, **respx**, **ruff**. Plus a `Dockerfile` (python:3.12-slim, non-root) + `docker-compose.yml`.
Makefile targets: `setup`, `dev`, `test`, `lint`, `fmt`, `gate`, `doctor`, `run-dev`.
**Use port 8000.** Port 5000 is often taken by AirPlay Receiver on macOS.

### B6. Repo layout
```
flagtown/
├── CLAUDE.md  PROGRESS.md  README.md  LICENSE (MIT)
├── .env.example  .gitignore  .python-version  pyproject.toml  uv.lock  Makefile  Dockerfile  docker-compose.yml
├── prompts/                      # AI prompts used (AI-tools disclosure)
├── scripts/  gate.py  gates.yaml  secret_scan.py
├── docs/  ARCHITECTURE.md  EXPERIMENT.md  RESULTS.md  API.md  MANUAL_SETUP.md  DEPLOY.md
│          DECISIONS.md  AI_TOOLS.md  DEMO_SCRIPT.md  gates/  screenshots/
├── data/personas.v1.json         # generated, committed
├── samples/demo-run/             # recorded Development run (events.jsonl + run.json), committed
├── runs/                         # git-ignored
├── backend/flagtown/
│   ├── main.py config.py logging.py cli.py
│   ├── api/      health.py citizens.py runs.py stall.py world.py mayor.py ws.py
│   ├── core/     events.py ids.py clock.py errors.py
│   ├── personas/ schema.py generator.py names.py
│   ├── flags/    gateway.py sdk_gateway.py fake_gateway.py world.py admin.py
│   ├── stall/    catalog.py render.py templates/stall.html
│   ├── agents/   llm.py citizen.py prompts/citizen_v1.md prompts/mayor_v1.md
│   ├── sim/      engine.py runner.py replay.py stats.py segments.py
│   ├── mayor/    analyze.py memo.py proposals.py executor.py
│   └── store/    db.py models.py repo.py
├── tests/  phase0/ … phase9/  fixtures/  golden/
└── frontend/README.md            # "Built in a later phase"
```

### B7. Configuration (`.env.example`; pydantic-settings; fail fast with a clear message on missing values)
```
APP_ENV=development
API_HOST=127.0.0.1
API_PORT=8000
CORS_ORIGINS=http://localhost:5173,http://localhost:3000

FLAGSMITH_API_URL=                    # blank = SDK SaaS default
FLAGSMITH_ENV_KEY_DEVELOPMENT=        # server-side keys look like ser.xxxxx
FLAGSMITH_ENV_KEY_PRODUCTION=
FLAGSMITH_ENV_KEY_CALIBRATION=
FLAGSMITH_ADMIN_API_KEY=              # Mayor actions; verify the auth header format in docs
FLAGSMITH_PROJECT_ID=
FLAGSMITH_EXPERIMENT_FLAG=stall_menu_layout
FLAGSMITH_METRIC_EVENT=add_to_cart
FLAGSMITH_FESTIVAL_FLAG=stall_festival_banner
FLAGSMITH_LANGUAGE_FLAG=stall_menu_language
FLAGSMITH_EVENTS_MAX_BUFFER=1

LLM_PROVIDER=groq                     # groq | openrouter | ollama | mock
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=
LLM_MODEL=                            # fast instruct model with JSON output; record the choice in DECISIONS.md
LLM_TEMPERATURE=0.7
LLM_MAX_TOKENS=300
LLM_TIMEOUT_S=30
LLM_CONCURRENCY=6
LLM_MAX_RPM=30

SIM_DEFAULT_POPULATION=400
SIM_SPAWN_INTERVAL_MS=350
SIM_SEED=42
WORLD_POLL_INTERVAL_S=3

DATABASE_URL=sqlite:///./data/flagtown.db
RUNS_DIR=./runs
STALL_ENVIRONMENT=calibration
```

### B8. Flagsmith resources and SDK facts
| Resource | Type | Values | Purpose |
|---|---|---|---|
| `stall_menu_layout` | multivariate flag | `a_la_carte` (control), `combo_first`. **Both labelled** | the experiment |
| `stall_festival_banner` | flag + string value | off by default; e.g. `🪔 Diwali special — free elaichi upgrade` | live-flip demo, **Development only** |
| `stall_menu_language` | remote config string | default `en`; segment override `hindi_readers → hi` | localisation (same in both variants, no confound) |
| `budget_students` | segment | `occupation = student` AND `budget_inr <= 40` | analysis |
| `slow_network` | segment | `network` in `2g,3g` | analysis |
| `hindi_readers` | segment | `preferred_language = hi` | language override |
| `add_to_cart` | metric | occurrence, higher is better | primary metric |
| `Combo-first menu` | experiment | 100% rollout, 50/50 | Development (pipeline tests), Production (official), Calibration (humans) |
| Managed warehouse | per env | on in all 3 envs | events are rejected without one |

SDK facts and gotchas (verify each one, A4):
- Init: `Flagsmith(environment_key=..., enable_events=True, event_processor_config=EventProcessorConfig(max_buffer_items=...))`. Verify the import path.
- `get_experiment_flag("stall_menu_layout", identifier=...)` resolves the variation **and records the exposure** in one call.
- `track_event("add_to_cart", identifier=..., value=...)` records the conversion. It must use the same identifier.
- `track_exposure_event(...)` exists for evaluate-now, record-later. Note it, but we don't need it.
- **Traits:** the docs show no traits parameter on `get_experiment_flag`. Check the source. If it's unsupported, set traits first via `get_identity_flags(identifier, traits={...})`. Document your finding.
- Experiments need identified users and **remote evaluation** (don't enable local evaluation).
- Events are batched (about every 10 s). **Buffered events are lost when the process exits.** Use `max_buffer_items=1` for CLI runs. Flush/close the SDK (verify the method) at run end and on server shutdown, before marking a run `completed`.
- Exposures dedupe per identity (the first variation seen counts). Conversions count only after the first exposure. Events older than 10 days or more than 24 h in the future are rejected. Batches over 2 MiB are rejected. Unmatched event names are silently ignored. Invalid events are skipped silently, so **turn on SDK debug logging in Development**.
- The flag is **locked while its experiment runs**. Setting a winner requires ending the experiment first (in the dashboard, unless you find a documented API/CLI).
- The SDK is synchronous: call it via `asyncio.to_thread`. Use one client per environment, reused.
- Define a `FlagsmithGateway` Protocol with two implementations: `SdkGateway` (real) and `FakeGateway` (in-memory, deterministic hash 50/50, records calls).

### B9. Citizens
`personas/generator.py` produces **400** citizens deterministically (seed 42) into `data/personas.v1.json`:
```json
{ "citizen_id": "c0042", "name": "Ananya Rao", "avatar_seed": 42, "home_tile": [12, 7],
  "traits": { "age": 21, "age_band": "young_adult", "occupation": "student", "budget_inr": 35,
    "price_sensitivity": "high", "hunger_level": 4, "time_pressure": "medium", "decision_style": "impulsive",
    "device": "low_end_android", "network": "3g", "preferred_language": "en", "diet": "veg",
    "tea_preference": "loves_chai", "population": "synthetic", "persona_version": "v1" } }
```
- `age` 16–75 → `age_band` teen (16–19) / young_adult (20–29) / adult (30–54) / senior (55+)
- `occupation`: student, software_engineer, auto_driver, shopkeeper, homemaker, nurse, teacher, office_clerk, delivery_rider, retiree. Keep it age-consistent.
- `budget_inr` 10–150 (skewed low), with correlated `price_sensitivity` (low/medium/high)
- `hunger_level` 1–5 · `time_pressure` low/medium/high · `decision_style` impulsive/deliberate/indecisive
- `device` low_end_android/mid_android/iphone/desktop, with correlated `network` 2g/3g/4g/wifi
- `preferred_language` en/hi (≈30% hi) · `diet` veg/eggetarian/non_veg · `tea_preference` loves_chai/neutral/prefers_coffee (≈15% coffee)
- **Names:** a curated, diverse pan-Indian list (≥150 first names, ≥100 surnames), assigned **independently of every other trait**. No stereotypes.
- `home_tile`: a walkable tile on a 32×20 grid, outside the plaza (13–18 × 7–12).
- `sim/segments.py` mirrors the B8 segment rules exactly. Segments are computed, not stored.

### B10. Kulhad Corner menu
| id | en | hi | ₹ | section |
|---|---|---|---|---|
| `cutting_chai` | Cutting chai | कटिंग चाय | 15 | chai |
| `masala_chai` | Masala chai | मसाला चाय | 20 | chai |
| `elaichi_chai` | Elaichi chai | इलायची चाय | 20 | chai |
| `filter_coffee` | Filter coffee | फ़िल्टर कॉफ़ी | 20 | chai |
| `samosa` | Samosa | समोसा | 15 | snacks |
| `vada_pav` | Vada pav | वड़ा पाव | 20 | snacks |
| `bun_maska` | Bun maska | बन मस्का | 25 | snacks |
| `poha` | Poha | पोहा | 30 | snacks |
| `combo_chai_samosa` | Chai + Samosa combo | चाय + समोसा कॉम्बो | 30 | combos |

- `a_la_carte`: Chai → Snacks → Combos, each item with an `Add` button.
- `combo_first`: a "Today's pick ⭐" hero with the combo and a one-tap `Add combo`, then Chai → Snacks. The combo isn't repeated, and nothing is pre-selected.
- `stall/render.py` returns:
  1. **Menu JSON** for the future storefront:
     ```json
     { "variant": "combo_first", "language": "en", "banner": null,
       "sections": [ { "id": "featured", "title": "Today's pick ⭐",
         "items": [ { "id": "combo_chai_samosa", "name": "Chai + Samosa combo", "price_inr": 30,
                      "description": "Cutting chai with a hot samosa", "cta": "Add combo", "one_tap": true } ] } ] }
     ```
  2. A **deterministic plain-text snapshot**: what the citizen reads, top to bottom. It includes the banner if one is on, and a variant-independent load note based on `network`, e.g. `(The page took about 6 seconds to load on your 3G connection.)`. Store `snapshot_sha256` with every decision.

### B11. Citizen agent (LLM)
- `agents/llm.py`: an async OpenAI-compatible client with presets for groq, openrouter, ollama (`http://localhost:11434/v1`) and mock. It handles the timeout, tenacity retries on 429/5xx/timeouts (exponential backoff + jitter, max 4 attempts), a semaphore (`LLM_CONCURRENCY`), an RPM limiter (`LLM_MAX_RPM`), and JSON mode if supported (verify). In Development, log the available models. Record the chosen model in DECISIONS.md.
- `agents/prompts/citizen_v1.md` system prompt (keep this intent; version and hash it):
  > You are role-playing one specific person, described below, who has just opened a small online chai stall menu on their phone. Stay strictly in character using only these traits. You are not an assistant and you don't know you are being studied. Read the menu exactly as shown. Decide what this person would realistically do in the next 20 seconds: add something to the cart, or leave. Real people often leave. Weigh budget, hunger, time pressure, tea preference, patience with their device and network, and how easy the menu is to act on. Reply ONLY with JSON matching the schema.
- User message = persona card in natural language + page snapshot + schema.
- **Output schema** (strict pydantic):
  ```json
  { "glance_thought": "≤14 words, first person",
    "decision": "add_to_cart | leave",
    "items": ["catalog ids; empty if leave"],
    "final_thought": "≤18 words, first person, why",
    "reason_tags": ["1–3 from enum"],
    "confidence": 0.0 }
  ```
- `reason_tags` enum: `fits_budget, over_budget, easy_choice, too_many_choices, good_value, poor_value, not_hungry, wants_coffee, no_time, slow_page, liked_item, felt_pushy, unclear_menu, language_friendly, curious_banner, other`
- **Validation:** drop unknown item ids. `add_to_cart` with no valid items gets one repair retry, then becomes an error. The server computes `cart_value_inr` from the catalog. Invalid JSON gets a repair prompt (max 2), then becomes an `error`. **Errors are never turned into decisions.** Count them per variant.
- Store per decision: model, temperature, prompt version + sha256, latency_ms, token usage if available, snapshot sha256.
- **Mock provider:** deterministic rules for tests and offline use only. Raise `IntegrityError` if it's used with production or calibration.

### B12. Simulation engine
- `run_id` = `run_<YYYYMMDD-HHMM>_<dev|prod|cal>_<4 base32>`. Citizen identifier = `ft-<env>-<run4>-<citizen_id>`, fresh per run (exposures dedupe per identity).
- Per citizen (async task, spawned every `SIM_SPAWN_INTERVAL_MS`):
  1. `citizen.spawned`
  2. set traits → read `stall_menu_language` + `stall_festival_banner`
  3. `get_experiment_flag` → variant → `citizen.assigned`. No variant → `citizen.excluded` with the reason.
  4. render the snapshot
  5. LLM decision → `citizen.thinking` (glance) → `citizen.decided`
  6. if `add_to_cart`: `track_event`
  7. `citizen.left`, then persist
- `stats.updated` every ~2 s. At run end: flush SDK events, wait, mark `completed`, emit `run.completed`. `POST /stop` lets in-flight citizens finish. One active run per environment at a time.
- **Recording:** every event is appended to `runs/<run_id>/events.jsonl`, plus `run.json` (config, model, prompt hash, persona hash, env, git sha, start/end).
- **Replay** (`sim/replay.py`): re-streams a recording over the same WS protocol, keeping relative timing × `speed` (0.25–8). It never calls Flagsmith or the LLM.
- **World poller** (`flags/world.py`): every `WORLD_POLL_INTERVAL_S`, read `stall_festival_banner` for the env; on change, emit `world.flags_changed`. The festival flag is used **only in Development**. Log a warning if it changes in Production during a run.

### B13. API contract (the frontend depends on these exact names; keep `docs/API.md` in sync)
REST: JSON, snake_case, ISO-8601 UTC. Errors use `{ "error": { "code": "...", "message": "..." } }`.
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | `{status, version, git_sha, flagsmith: {development, production, calibration}, llm}` |
| GET | `/api/config` | envs, experiment name, hypothesis, flag keys, variants, prompt version, model |
| GET | `/api/citizens?limit=&offset=&segment=` | personas + computed `segments` |
| GET | `/api/citizens/{citizen_id}` | persona + decisions across runs |
| POST | `/api/runs` | `{environment, population_size, mode: "live"\|"mock"}` → `{run_id, status}` |
| GET | `/api/runs` · `/api/runs/{run_id}` | list · detail (status, counts) |
| POST | `/api/runs/{run_id}/stop` | graceful stop |
| GET | `/api/runs/{run_id}/stats?segment=` | stats (B14) + `flagsmith_result` |
| GET | `/api/runs/{run_id}/decisions?variant=&decision=&segment=&limit=&offset=` | decisions |
| GET | `/api/runs/{run_id}/decisions/{citizen_id}` | full decision incl. snapshot text |
| POST | `/api/runs/{run_id}/flagsmith-result` | record the official result (if no API exists) |
| GET | `/api/world?environment=` | `{environment, festival_banner: {enabled, text}, menu_language_default, updated_at}` |
| GET | `/api/stall/menu?identifier=&environment=` | menu JSON (records exposure) |
| POST | `/api/stall/cart` | `{identifier, environment, items}` → `{cart_value_inr, tracked}` |
| POST | `/api/mayor/brief/{run_id}` | generate memo + proposals |
| GET | `/api/mayor/memos/{memo_id}` | `{memo_id, run_id, markdown, facts, created_at}` |
| GET | `/api/mayor/proposals?status=` | proposals |
| POST | `/api/mayor/proposals/{id}/approve` · `/reject` | approval (B15) |
| GET | `/api/audit?limit=` | audit log |
| GET | `/stall` | human calibration page |

WebSocket `WS /ws/runs/{run_id}?replay=false&speed=1`. Envelope:
`{ "seq": 1042, "type": "citizen.decided", "run_id": "…", "ts": "…", "citizen_id": "c0042", "data": {…} }`

| Event type | `data` |
|---|---|
| `snapshot` (sent on connect) | current stats + last 50 decisions |
| `run.started` | `{environment, population_size, mode, model, prompt_version}` |
| `citizen.spawned` | `{name, avatar_seed, home_tile, traits_summary:{occupation, age_band, budget_inr, network, preferred_language}}` |
| `citizen.assigned` | `{variant, language, banner_text}` |
| `citizen.thinking` | `{glance_thought}` |
| `citizen.decided` | `{decision, items, cart_value_inr, final_thought, reason_tags, confidence, latency_ms}` |
| `citizen.left` · `citizen.error` · `citizen.excluded` | `{}` · `{stage, message}` · `{reason}` |
| `stats.updated` | stats (B14) |
| `world.flags_changed` | `{festival_banner:{enabled, text}}` |
| `run.completed` · `run.failed` | `{totals}` · `{message}` |
| `mayor.memo_ready` · `proposal.created` · `proposal.updated` | `{memo_id}` · `{proposal}` |

### B14. Stats and segments (`sim/stats.py`, labelled "local mirror")
- Per variant: `exposures, conversions, conversion_rate, avg_cart_value_inr, errors, excluded`
- Per segment (`all, budget_students, slow_network, hindi_readers`): the same breakdown per variant
- `top_reasons` (top 5 per variant)
- `guardrail.felt_pushy_rate` per variant

### B15. Mayor agent (Track 02)
1. **Facts (computed in code):** stats + up to 3 representative quotes per variant + the Flagsmith result. Check (A4) whether experiment results can be read via the CLI/Admin API. If yes, fetch them (`source: "flagsmith_api"`). If not, provide `POST /flagsmith-result` + `flagtown results record` for typing in the dashboard numbers (`source: "entered_from_dashboard"`).
2. **Memo:** the LLM (`mayor_v1.md`) writes narrative only, around **code-templated numbers**. A post-check confirms that every number in the text appears in the facts. Otherwise regenerate (max 2), then fall back to a template-only memo. Sections: Verdict · Hypothesis · Setup · Results (Flagsmith official + local mirror) · By segment · Why (reasons + quotes) · Guardrail · Caveats · Proposed actions.
3. **Proposals:** state machine `pending → approved | rejected → executed | failed`. Kinds:
   - `set_winner_value` (Production; gated on an `experiment_ended: true` confirmation)
   - `create_followup_flag` (a new multivariate flag with 2–3 variants derived from the top leave reasons; never starts an experiment)
   - `toggle_flag` (e.g. the festival banner in Development)
   - Fields: `id, kind, title, rationale, environment, risk, reversible, commands (exact, verbatim), status, created_at, decided_by, decided_at, executed_at, result`
4. **Approval:** `POST /approve` with `{approver, confirm_environment, experiment_ended}`, or `flagtown mayor approve <id>` (which asks for the environment name to be typed). Production requires the typed confirmation.
5. **Executor:** Flagsmith CLI first (discover commands via `--help`), Admin API fallback (verify endpoints and auth in docs). Supports `--dry-run`. Every attempt is written to `audit_log`.
6. Log the Mayor's duration vs a documented manual baseline, for an honest "time saved" claim.

### B16. Calibration with real humans (Phase 8)
`GET /stall` is a mobile-friendly Jinja page. It sets cookie `ft_vid` (uuid4); identifier `ft-human-<12 chars>`, trait `population=human`, **Calibration environment only**. Exposure is recorded on render; `Add` buttons call `POST /api/stall/cart` → `track_event`. Show a consent line ("Hackathon experiment · no personal data collected"). Collect no personal data and take no payment. `docs/DEPLOY.md` covers a Cloudflare quick tunnel (`cloudflared tunnel --url http://localhost:8000`) and Docker deployment to Render/Railway (SQLite there is ephemeral).

### B17. CLI (`uv run flagtown …`, Typer + Rich; readable output matters for Track 02)
`doctor [--env] [--offline]` · `personas generate|show` · `run --env --size --mode` (live Rich table) · `replay <run_id> --speed` · `stats <run_id> --segment` · `results record <run_id>` · `mayor brief|list|approve|reject|execute [--dry-run]` · `export-sample <run_id>`

### B18. Persistence
SQLModel tables: `runs, citizens, decisions, memos, proposals, audit_log, flagsmith_results`, created on startup. The DB and `runs/` are git-ignored; `samples/demo-run/` is committed.

---

## PART C — PHASES AND GATES
Every gate also reruns all earlier phases' offline tests and the secret scan. Times are targets in IST.

### Phase 0 — Scaffold and gate machinery · MUST · target Fri 27 Nov 7:30 PM
**Build:** the uv project, the B6 layout, config (B7), structlog logging, `/api/health`, Makefile, `.gitignore`, `.env.example`, MIT license, README skeleton, `scripts/gate.py` + `gates.yaml` + `secret_scan.py` + pre-commit hook, `PROGRESS.md`, `docs/DECISIONS.md`.
**Manual:** MT-01, MT-02 (B-manual list below).
**Gate 0:**
- automated: config loads from `.env.example` defaults; a missing required key gives a clear error; `/api/health` returns 200 with all fields; the secret scanner catches a planted fake key in a temp fixture and passes a clean tree; `git check-ignore .env` succeeds; `make dev` starts and stops cleanly (subprocess test)
- human: H1 the repo is visible on GitHub with the first commit pushed

### Phase 1 — Flagsmith connection · MUST · target Fri 10:00 PM
**Build:** `FlagsmithGateway` Protocol, `SdkGateway`, `FakeGateway`, `flagtown doctor`, verified SDK signatures in DECISIONS.md, the CLI verified with `flagsmith --help`.
**Manual:** MT-03 to MT-10 (Development only for now), MT-11, MT-12.
**Gate 1:**
- automated: `FakeGateway` buckets 1,000 ids between 45% and 55% per variant, and is deterministic across runs; the gateway contract test runs against the fake
- live (required): `flagtown doctor --env development` is all ✅ (keys, flags, variant labels, segments evaluate correctly for 3 test identities, metric name, CLI present, LLM ping); a smoke test with 3 fresh identities calls `get_experiment_flag` + `track_event` and flushes without error
- human: H1 the 3 smoke identities appear in the Development experiment's Exposures panel (screenshot saved to `docs/screenshots/`)

### Phase 2 — Citizens and menu · MUST · target Fri 11:59 PM
**Build:** persona generator + `data/personas.v1.json`, the segments mirror, catalog, renderer (menu JSON + snapshot; en/hi; banner on/off; network load note).
**Gate 2:**
- automated: generating twice produces identical file sha256; trait distributions are within ±5% of targets; ages are consistent with occupations; names are statistically independent of occupation and budget (chi-square p > 0.01); golden snapshot tests for 2 variants × 2 languages × banner on/off; both variants contain identical item ids and prices; the combo price equals cutting chai + samosa; segment rules unit-tested
- live (required): the local segment mirror matches Flagsmith segment membership for 9 test identities in Development

### Phase 3 — Simulation engine (offline) · MUST · target Sat 28 Nov 1:00 AM
**Build:** EventBus, engine pipeline (FakeGateway + mock LLM), SQLite store, JSONL recording, the WebSocket endpoint with the `snapshot` event, replay, and the mock-integrity block.
**Gate 3:**
- automated: a 30-citizen mock run completes; each citizen's events arrive in order (spawned → assigned → thinking → decided → left); totals are consistent (exposures = assigned, conversions = add_to_cart decisions); `events.jsonl` line count = emitted events; replay reproduces the same sequence with relative timing within ±10%; a WS test client gets `snapshot` and then live events; mock in production/calibration raises `IntegrityError`; stop mid-run ends `stopped` with no orphan tasks
- human: H1 I watch a mock run stream with `websocat ws://127.0.0.1:8000/ws/runs/<id>` and see events flowing

**Rest block:** Sat 1:00 AM to 8:00 AM IST, no phase scheduled.

### Phase 4 — Real citizens (LLM) · MUST · target Sat 11:30 AM
**Build:** the provider client, `citizen_v1` prompt, schema validation, repair, retries, rate limiting, per-decision metadata.
**Gate 4:**
- automated (respx-mocked LLM): invalid JSON → repair → error path; unknown items dropped; cart value computed server-side; a 429 retries with backoff; the prompt text is byte-identical for both variants given the same persona (only the snapshot differs); the prompt contains no banned words (`A/B`, `variant`, `experiment`, `hypothesis`, `test group`)
- live (required): a 20-citizen live Development run against real Flagsmith + the LLM: error rate < 5%; both variants assigned; 100% of decisions schema-valid; `track_event` calls = add_to_cart decisions; events flushed
- human: H1 I read 10 printed decisions and confirm they are in character and sensible; H2 the conversions appear in the Development experiment

### Phase 5 — API, stats, world flags · MUST · target Sat 2:00 PM
**Build:** stats + segments, the full B13 REST + WS contract, world poller, `export-sample`, `samples/demo-run/` committed, `docs/API.md`.
**Gate 5:**
- automated: every endpoint has a contract test (response validates against its model, error format correct); stats maths is checked against a hand-computed fixture; `docs/API.md` matches the generated OpenAPI (a test regenerates and diffs it); the sample run replays end to end; CORS headers are present for the configured origins
- live (required): with a test waiting up to 10 s, I toggle `stall_festival_banner` in the Flagsmith Development dashboard and `world.flags_changed` arrives
- human: H1 I did the toggle and saw the event

### Phase 6 — Mayor agent · MUST · target Sat 5:00 PM
**Build:** facts, the memo with the number-check, proposals, the approval state machine, the executor (CLI first, Admin API fallback, dry-run), the audit log, the Mayor CLI commands.
**Gate 6:**
- automated: the number-check rejects a memo containing an invented number; only legal state transitions are allowed; a Production approval without typed confirmation is rejected (HTTP 403 and in the CLI); `set_winner_value` without `experiment_ended` is rejected; dry-run prints the exact command and changes nothing; every attempt writes an audit row
- live (required): a Development `toggle_flag` proposal → approve → execute → read back via the SDK confirms the flag really changed → audit row says `executed`
- human: H1 I read one generated memo and confirm it's clear and its numbers match the stats

### Phase 7 — Official Production run · MUST · target Sat 6:30 PM
**Before building:** freeze `docs/EXPERIMENT.md` (B3 + prompt sha256 + model + persona sha256), commit, `git tag preregistration`, push. **Ask for my typed approval** before touching Production.
**Manual:** MT-10 for Production (create + launch the experiment).
**Then:** run 400 citizens in Production, flush, record.
**Gate 7:**
- automated: `run.json`'s prompt sha256, model and persona sha256 equal the values in EXPERIMENT.md; local exposures = citizens processed minus excluded; error rate < 3%; flush confirmed; the festival flag was unchanged during the run
- human: H1 the Production experiment's Exposures panel shows ≈ the local exposure count (screenshot saved); H2 I approved the Production steps in chat

### Phase 8 — Calibration page + deploy docs · SHOULD · target Sat 9:00 PM
**Build:** the `/stall` page, Calibration env support, `docs/DEPLOY.md`, Dockerfile + compose.
**Manual:** MT-10 for Calibration, MT-15.
**Gate 8:**
- automated: `/stall` renders both variants correctly for forced test identities; the `ft_vid` cookie is stable across reloads; cart posts track the event with the right value; Production and synthetic identifiers are rejected on this page; the Docker image builds (if Docker is installed; otherwise this one check is marked "not applicable" and noted)
- human: H1 a phone on mobile data opens the tunnel URL, adds to cart, and the conversion appears in the Calibration experiment

### Phase 9 — Results and docs · MUST · target Sun 29 Nov 12:00 PM
**Build (after Flagsmith's result settles):** MT-14 → `flagtown results record` → Mayor brief → `docs/RESULTS.md`; README (sections below), `ARCHITECTURE.md` (Mermaid: components + one sequence diagram of a citizen visit), `MANUAL_SETUP.md`, `AI_TOOLS.md`, `DEMO_SCRIPT.md` (3-minute script).
README sections: title + tagline + screenshot placeholder · Problem (with the 31k math) · Solution · How Flagsmith is used (feature → file) · Experiment design · Results · Architecture · Quickstart (mock mode with no keys, then live) · CLI · API · Limitations and ethics · AI tools used · License.
**Gate 9:**
- automated: a fresh clone into a temp dir → `make setup` → `flagtown doctor --offline` → a mock run, all succeed; the README contains every required section (a heading check); all relative links in `docs/` resolve; the secret scan passes on the **full git history**; RESULTS.md cites the Flagsmith result source
- human: H1 I've read the README end to end and could explain it

### Manual task list (guide me through each one when its phase arrives)
- **MT-01** Register for Toggle Wars on wemakedevs.org (Register now; add teammates if any).
- **MT-02** Create the public GitHub repo `flagtown` (MIT), clone it, confirm `origin`. *(Done before this session.)*
- **MT-03** Flagsmith: sign up at app.flagsmith.com → organisation → project **FlagTown**. Make sure the environments **Development**, **Production** and **Calibration** exist.
- **MT-04** Copy each environment's **server-side SDK key** into `.env`.
- **MT-05** Create an Admin API key/token → `FLAGSMITH_ADMIN_API_KEY`; note the project ID.
- **MT-06** Create the three flags from B8, with **labelled** variations.
- **MT-07** Enable the **Flagsmith Managed Warehouse** in each environment.
- **MT-08** Create the metric `add_to_cart` (occurrence, higher is better).
- **MT-09** Create the three segments + the `stall_menu_language` override (`hi`).
- **MT-10** Create + launch the experiment `Combo-first menu` (hypothesis from B3; flag `stall_menu_layout`; everyone; 100%; 50/50; metric `add_to_cart`): Development in Phase 1, Production in Phase 7, Calibration in Phase 8.
- **MT-11** Get an LLM API key (Groq or OpenRouter) → `.env`.
- **MT-12** Install and authenticate the Flagsmith CLI: `brew install Flagsmith/tap/flagsmith`, then follow docs.flagsmith.com → CLI for auth.
- **MT-13** Save screenshots of the Flagsmith panels to `docs/screenshots/` when asked.
- **MT-14** End the Production experiment in the dashboard once the result settles.
- **MT-15** Share the calibration tunnel link with 30–50 real people.

---

## PART D — REPORT FORMATS

### D1. `PROGRESS.md` (keep exactly this structure; a progress mentor reads it)
```
# FlagTown — Progress
Deadline: 2026-11-29 20:00 IST · Last updated: <YYYY-MM-DD HH:MM IST>

## Phase board
| Phase | Name | Priority | Status (todo/building/gate-failed/passed/cut) | Target | Passed at | Gate report |
|---|---|---|---|---|---|---|

## Manual tasks
| ID | Task | Status | Notes |

## Log
### <YYYY-MM-DD HH:MM IST> — Phase <N> <passed|gate failed|in progress>
- Built:
- Gate: <x/y automated · live: pass/fail · human: H1 ✓ …>
- Decisions:
- Problems / fixes:
- Next:
```

### D2. Gate report (`docs/gates/phase-N.md`, also printed)
```
🚦 GATE <N> — <name>: PASS | FAIL
Time: <IST> · Commit: <sha>
Lint/format: ✅/❌
Offline tests (phases 0–N): <passed>/<total> ✅/❌   <failures listed by name>
Live checks: <list with ✅/❌/N.A. and the reason>
Secret scan: ✅/❌
Human checks: H1 <text> ✅ confirmed / ⏳ waiting …
Verdict: PASS → waiting for "proceed"   |   FAIL → fixing (attempt <k>/3)
```

### D3. Phase report (printed after a gate passes)
```
✅ PHASE <N> COMPLETE — <name>
Built:            <bullets>
Try it yourself:  <exact commands + expected output>
Decisions:        <D-xxx>
Manual tasks:     <done / pending>
Time check:       <now IST> · hours left: <n> · on track? <yes / at risk>
Next:             Phase <N+1> — <name> (type "proceed")
🗣 Explain it to a judge: <4 plain-English lines>
```

---

## PART E — DO NOT
Start a phase before the previous gate passes and I type `proceed` · weaken, skip or delete tests to pass a gate · build the React UI · invent Flagsmith endpoints or SDK parameters · tune prompts per variant or after seeing results · use mock mode for official results · mix humans and synthetic citizens in one Flagsmith experiment · touch Production without my typed approval · commit secrets, DB files or `runs/` · let the LLM produce numbers in the memo · leave buffered events unflushed · use `sudo` · work for long stretches without a gate or phase report.
