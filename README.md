# FlagTown

**A/B tests tell you which version won. FlagTown tells you why — before you have traffic.**

![The FlagTown town UI replaying a recorded live run: citizens carry flags in their variant's colour, read the menu and say why they bought or left](docs/screenshots/town-replay.jpg)

FlagTown is a pixel-art town of AI citizens that pre-flights A/B tests through **Flagsmith
Experimentation**. Each of its 400 citizens is a real Flagsmith identity with traits: age,
budget, occupation, network speed, language and more. They visit **Kulhad Corner**, a small
online chai stall. Flagsmith assigns each one a menu variant. The citizen, an LLM in character,
reads the page their variant rendered, decides whether to add something to the cart, and says
why. Real exposure and conversion events go to Flagsmith, which computes the result. A **Mayor**
agent then explains it and proposes Flagsmith changes, which run only after a person approves.

Built for Toggle Wars (WeMakeDevs × Flagsmith, 26–29 Nov 2026), Track 01 "Test Something Real"
and Track 02 "AI Agents and Feature Flags". Every phase passed a test gate: [PROGRESS.md](PROGRESS.md),
[docs/gates/](docs/gates/).

## Problem

Small teams rarely have the traffic for a trustworthy A/B test. Detecting a lift from 5% to 5.5%
conversion takes about **31,000 visitors per variant**:

```
n = (z₀.₉₇₅ + z₀.₈)² × (p₁(1−p₁) + p₂(1−p₂)) / (p₂ − p₁)²
  = (1.960 + 0.842)² × (0.0475 + 0.0520) / 0.005²  ≈ 31,231 per variant
```

That's a two-proportion test at α = 0.05 (two-sided) and 80% power. A new chai stall gets nowhere
near that. Teams ship on gut feel, or "simulate traffic" with a random-number script that has the
answer built in, so it can't tell them anything they didn't assume.

## Solution

Run the experiment exactly as you would with real users, through real Flagsmith Experimentation,
but with synthetic visitors whose behaviour comes **from the page itself**:

- A citizen sees the menu its variant rendered, as text, top to bottom, including a load note for
  its network. It decides as that person would, under one prompt that is identical for every
  variant and never mentions a test.
- Every decision comes with a reason: a first-glance thought, a final thought and reason tags. So
  the result says *why*: "over budget", "easy choice", "slow page".
- Flagsmith records the exposures and conversions and computes the official result. FlagTown
  keeps a local mirror, which it labels as such.
- The Mayor turns numbers and reasons into a memo. Every number in it comes from code and is
  checked. It proposes the next Flagsmith changes as exact commands, which wait for a human.

It's directional, not proof (see [Limitations and ethics](#limitations-and-ethics)). The
point is to catch a bad layout, or find out why a good one works, before spending real traffic.
Related research: UXAgent (Lu et al., CHI EA 2025) and Generative Agents (Park et al., 2023).

## How Flagsmith is used

| Flagsmith feature | What FlagTown does with it | Where |
|---|---|---|
| Server-side SDK, remote evaluation, events on | One client per environment, flushed after every event and at shutdown, so no buffered event is lost | [`flags/sdk_gateway.py`](backend/flagtown/flags/sdk_gateway.py) |
| Identities and traits | Every citizen is an identity (`ft-<env>-<run>-<citizen>`) with its persona traits | [`flags/sdk_gateway.py`](backend/flagtown/flags/sdk_gateway.py), [`sim/engine.py`](backend/flagtown/sim/engine.py) |
| `get_experiment_flag` | Assigns the variant **and records the exposure** in one call | [`sim/engine.py`](backend/flagtown/sim/engine.py) |
| `track_event` | Sends `add_to_cart` with the cart value, for the same identifier | [`sim/engine.py`](backend/flagtown/sim/engine.py) |
| Multivariate flag with labelled variations | `stall_menu_layout`: `a_la_carte` (control) vs `combo_first` | [`flags/provision.py`](backend/flagtown/flags/provision.py) |
| Segments and a segment override | `budget_students`, `slow_network`, `hindi_readers`. `stall_menu_language` → `hi` for Hindi readers | [`flags/provision.py`](backend/flagtown/flags/provision.py), mirrored in [`sim/segments.py`](backend/flagtown/sim/segments.py) |
| Experiments and metrics | `Combo-first menu`, metric `add_to_cart` (occurrence, higher is better), 50/50, created per environment | [`flags/provision.py`](backend/flagtown/flags/provision.py) |
| Experiment results API | The official result (`n`, `sum`, inference) is fetched and stored with its source | [`mayor/results.py`](backend/flagtown/mayor/results.py) |
| Environments | Development (pipeline tests, the live demo), Production (the official synthetic run), Calibration (real humans only, never mixed) | [`config.py`](backend/flagtown/config.py), [`api/stall.py`](backend/flagtown/api/stall.py) |
| Flag polling | The festival banner flag can be flipped in the dashboard mid-run; the town sees it within seconds | [`flags/world.py`](backend/flagtown/flags/world.py) |
| Flagsmith CLI, Admin API fallback | Provisioning, and the Mayor's approved actions: CLI first, verified Admin API endpoints if the CLI can't | [`flags/cli_runner.py`](backend/flagtown/flags/cli_runner.py), [`flags/admin.py`](backend/flagtown/flags/admin.py), [`mayor/executor.py`](backend/flagtown/mayor/executor.py) |
| Managed warehouse | On in all three environments (events are rejected without one); checked by `flagtown doctor` | [`doctor.py`](backend/flagtown/doctor.py) |

## Experiment design

Pre-registered and frozen in git (tag `preregistration`) before the official run:
[docs/EXPERIMENT.md](docs/EXPERIMENT.md).

- **Hypothesis:** if Kulhad Corner's menu leads with a featured one-tap "Chai + Samosa ₹30" combo
  instead of listing items à la carte, more visitors will add something to their cart, because one
  bundled decision takes less effort, especially for budget-conscious and time-pressed visitors.
- **Fairness:** identical items and prices in both variants. The combo costs exactly chai ₹15 +
  samosa ₹15, so there's no discount. Only order and prominence differ. Nothing is pre-selected,
  and there are no timers.
- **Metric:** `add_to_cart` (occurrence, higher is better, value = cart ₹). Everyone, 100% rollout,
  50/50, 400 synthetic citizens in Production with fresh identifiers.
- **Frozen:** the prompt (`citizen-v2` and its sha256), the model, temperature, the persona file's
  sha256 and the scenario pack's sha256. Gate 7 checks the official run against them.
- **Stopping rule:** all 400, flush, then wait for Flagsmith's result to settle. No peeking: the
  official run is variant-blind while it runs.
- **Guardrail:** the `felt_pushy` reason rate per variant.

Any A/B test can be a scenario pack: a folder with the page, items, variants and prompt
([`scenarios/`](backend/flagtown/scenarios/)). A second pack, a prepaid mobile recharge page, ships
with the tests to prove it.

## Results

The official result of the 400-citizen Production run, with its Flagsmith source, the local
mirror, segments, reasons and the guardrail: [docs/RESULTS.md](docs/RESULTS.md). The committed
40-citizen Development recording in [`samples/demo-run/`](samples/demo-run/) replays on a fresh
clone with no keys.

## Architecture

```
Flagsmith (Development · Production · Calibration)
   ▲ server SDK: identities, traits, get_experiment_flag, track_event      ▲ CLI / Admin API (approved only)
   │                                                                       │
FlagTown backend (Python 3.12, FastAPI)
   personas → engine: traits → variant + exposure → page → LLM citizen → decision → conversion
   EventBus → WebSocket + events.jsonl (record and replay) · SQLite · Mayor (memo → proposals → approval → executor)
   ▼ REST + WebSocket
Town UI (React, canvas) at /town/
```

Components, and the sequence of one citizen's visit: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quickstart

Needs macOS or Linux with [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 itself), and
Node 18+ for the town UI.

**Offline, no keys** (mock citizens, a fake Flagsmith, Development only):

```bash
make setup
```

```bash
uv run flagtown doctor --offline
```

```bash
uv run flagtown run --env development --size 20 --mode mock
```

**The town UI**, replaying the committed live recording (still no keys):

```bash
make ui-setup && make ui
```

```bash
make dev
```

Then open http://127.0.0.1:8000/town/ and press "Watch the visits".

**Live** (real Flagsmith and a real LLM): fill `.env` as in [docs/MANUAL_SETUP.md](docs/MANUAL_SETUP.md), then:

```bash
uv run flagtown provision --env development
```

```bash
uv run flagtown doctor --env development
```

```bash
uv run flagtown run --env development --size 20 --mode live
```

`make test` runs every offline test, and `make gate P=<n>` runs a phase's gate.

## CLI

`uv run flagtown --help` lists everything. Runs have plain names: `flagtown runs` lists them as
Run 1, Run 2, … and any command takes the name, the number or `latest`, e.g.
`uv run flagtown mayor brief 4`. The main commands:

| Command | What it does |
|---|---|
| `runs` | Lists runs by name, newest first |
| `doctor [--env E] [--offline]` | Checks config, keys, tools and, with `--env`, the live Flagsmith setup (read-only) |
| `provision --env E [--dry-run]` | Creates what's missing in Flagsmith through its CLI; Production needs `--confirm-environment production` |
| `run --env E --size N --mode live\|mock [--blind]` | Runs a simulation with a live table; the recording goes to `runs/<run_id>/` |
| `decisions <run_id>` | A run's decisions and its variant-blind realism report |
| `replay <run_id> --speed S` | Re-streams a recording; never calls Flagsmith or the LLM |
| `results fetch <run_id>` · `results record <run_id>` | Reads the official result from Flagsmith's API, or records the dashboard's numbers |
| `mayor brief\|memo\|list\|approve\|reject\|execute [--dry-run]\|tidy` | The Mayor: report, suggestions, typed human approval, execution with an audit trail. It never keeps two open suggestions for the same change |
| `export-sample` · `import-sample` | Commits a finished recording to `samples/`, or loads one into the database |
| `world show\|watch` · `scenarios` · `personas generate\|show` | The festival banner, the scenario packs and the 400 citizens |

## API

REST and WebSocket, documented from the app's own OpenAPI schema: [docs/API.md](docs/API.md).
The WebSocket `/ws/runs/{run_id}` streams a run live, or replays a recording with
`?replay=true&speed=4`. The town UI is built only on these endpoints.

## Limitations and ethics

- **Synthetic citizens are directional, not proof.** LLMs can behave more "rationally" than people,
  and share a model's biases. The Calibration environment exists to check the direction with real
  humans (`/stall`, cookie-only, no personal data, no payment). Humans and synthetic citizens are
  never mixed in one experiment.
- **No tuning toward a result.** The prompt is identical across variants and frozen before the
  official run. Tuning runs were variant-blind, and the mock provider can't run in Production or
  Calibration. A "no difference" result is a valid result.
- **Errors are never decisions.** Invalid output, timeouts and over-budget carts are counted as
  errors per variant, not turned into conversions.
- **Personas** are generated from a fixed seed. Names come from a diverse pan-Indian list,
  assigned independently of every other trait (tested), to avoid stereotypes.
- **Small samples** are labelled "too few" below 10 citizens, in the memo and in the UI.
- **The Mayor** never runs anything without a typed human approval. Anything that reaches Production
  needs "production" typed, and every attempt is written to an audit log.

## AI tools used

Claude Code wrote the code, tests and docs against a human-written brief, with a test gate for
every phase. The citizens and the Mayor's narrative use an LLM through Groq. Models, prompts and
hashes: [docs/AI_TOOLS.md](docs/AI_TOOLS.md).

## License

MIT. See [LICENSE](LICENSE).
