# FlagTown knowledge base

Everything about why FlagTown is built the way it is: the problem, the architecture, each
technology and decision, what it adds to plain Flagsmith, how it scales, and the numbers. Every
number has a source in this repository: a test, a run's `run.json`, a decision in
[DECISIONS.md](DECISIONS.md), or a calculation shown here. Estimates are labelled as estimates.

## 1. The problem, in numbers

A trustworthy A/B test needs traffic that small teams don't have.

| Fact | Number | Source |
|---|---|---|
| Visitors per variant to detect 5% → 5.5% conversion (two-sided α = 0.05, 80% power) | **31,231** | the formula in [README.md](../README.md#problem) |
| Visitors for both variants together | **62,462** | the same, ×2 |
| Days that takes at 100 visitors a day (a small online shop) | **about 625 days** | 62,462 ÷ 100 |
| What a test tells you about *why* | nothing: only which variant converted more | how A/B tests work |

So small teams ship on gut feel, or "simulate traffic" with a random-number script that already
contains the answer.

## 2. What FlagTown does instead

Before you have the traffic, FlagTown runs the same experiment through real Flagsmith
Experimentation, with AI citizens whose decisions come **from the page itself**, and every
decision comes with a reason.

| | Plain Flagsmith with real users | Random "simulated traffic" | FlagTown |
|---|---|---|---|
| Real flags, experiment, metric, official result | yes | sometimes | **yes**, the same Flagsmith experiment machinery |
| Needs real traffic | ~62,000 visitors for this effect size | no | **no**: 400 citizens |
| Result comes from the page | yes (people read it) | no: the answer is coded in | **yes**: the AI reads the page its variant rendered |
| Says *why* | no | no | **yes**: a reason for every decision, reason tags per variant |
| Proposes the next step | no | no | **yes**: the Mayor writes Flagsmith changes, run only after a person approves |
| Proof | needs real traffic | none | **directional, not proof**: calibration with real people checks the direction |

FlagTown does not replace a real A/B test. It is a **pre-flight**: it catches a bad layout, or
explains a good one, before real traffic is spent. The result is directional (section 10).

## 3. Architecture

```
Flagsmith SaaS: Development · Production · Calibration
   flags · segments · identities with traits · experiments · metrics · warehouse
     ▲ server SDK (assign + exposure, conversion events)      ▲ CLI / Admin API (approved only)
     │                                                        │
FlagTown backend (Python 3.12, FastAPI)
   personas → engine → page renderer → AI citizen → validation → events
   EventBus → WebSocket + events.jsonl · SQLite · Mayor (facts → report → suggestions → approval → executor)
     ▼ REST + WebSocket
Town UI (React + canvas), served by the same server at /town/
```

The diagrams with every component, and the sequence of one citizen's visit, are in
[ARCHITECTURE.md](ARCHITECTURE.md).

**One citizen's visit:**
1. The citizen becomes a Flagsmith identity with traits.
2. `get_experiment_flag` assigns the variant and records the exposure.
3. The scenario renders that variant's page as text.
4. The AI decides in character and gives a reason.
5. FlagTown validates the answer.
6. A purchase is sent as `track_event`.
7. Everything is recorded and replayable.

## 4. Every technology, and why

| Technology | Why this one | The alternative we didn't pick |
|---|---|---|
| **Python 3.12 via uv** | Flagsmith's server SDK is Python; uv installs the exact Python and locked dependencies in seconds, so a fresh clone runs (tested in Gate 9) | System Python: versions differ per machine |
| **FastAPI + uvicorn** | Async (hundreds of citizens wait on the AI at once), typed request and response models, OpenAPI generated, so [API.md](API.md) is generated and tested against the code | Flask: synchronous, no typed contract |
| **Pydantic v2** | Every AI answer is validated against a strict schema; invalid answers are repaired once or become errors, never decisions | Hand-written checks |
| **Flagsmith server SDK, remote evaluation** | Experiments need identities and remote evaluation; `get_experiment_flag` records the exposure in the same call | Local evaluation: experiments don't count |
| **Flagsmith CLI first, Admin API fallback** | The brief recommends the CLI for agents; the Admin API covers what the CLI can't (experiments, results), with each endpoint verified first | Hand-made HTTP calls everywhere |
| **OpenAI-compatible AI client (httpx)** | One client for Groq, Gemini, OpenRouter and Ollama; switching provider is three lines in `.env` (proven: Groq → Gemini, D-040) | One vendor's SDK |
| **SQLite (SQLModel)** | Zero setup, one file, enough for thousands of decisions; the schema is typed | Postgres: a server to run for a hackathon |
| **JSONL recording of every event** | Any run replays exactly, for free, without keys; the committed recording works on a fresh clone | Re-running the AI to show a run again |
| **WebSocket** | The town and results update live as citizens decide | Polling every second |
| **React 18 + TypeScript + canvas** | Typed UI, a small bundle (about 61 KB gzipped); one canvas draws 400 citizens smoothly | A game engine (PixiJS): heavier, more to learn |
| **Typer + Rich CLI** | Every action is scriptable and readable (Track 02 rewards a CLI) | Only a UI |
| **pytest, Vitest, ruff** | A test gate per phase; lint is part of the gate | Manual checking |

## 5. Every major decision, and why

All 42 are in [DECISIONS.md](DECISIONS.md). The ones that shape the result:

| Decision | Why | Proof |
|---|---|---|
| **The prompt is identical for both variants and never mentions a test** | Otherwise the AI could guess the hypothesis and play along | test: banned words (`A/B`, `variant`, `experiment`, …) are absent; byte-identical prompts per persona |
| **Pre-registration, frozen and tagged in git before the official run** | Nobody can tune after seeing results | `preregistration-v2` tag; Gate 7 compares the run's hashes with the frozen ones |
| **Variant-blind while the official run runs** | Nobody can stop early on a lucky lead | the CLI table pools; the UI hides an unfinished Production run; the Mayor refuses to report it (tested) |
| **Fairness enforced in the scenario format** | The only difference between variants is order and prominence | loading fails if variants show different items; the combo costs exactly its parts (tested) |
| **Errors are never decisions** | A broken answer must not count as "left" or "bought" | errors are counted per variant; Gate 7 needs under 3% |
| **One neutral budget repair** | A citizen with ₹20 can't "buy" a ₹30 combo; the same one sentence for both variants | D-028, tested |
| **Numbers in the Mayor's report come from code, never the AI** | AI can invent numbers | every number in the text must exist in the facts, or the report is regenerated, then replaced by a template (tested) |
| **No change without a typed human approval** | Track 02 requires a human step; anything touching Production needs "production" typed | HTTP 403 / CLI refusal without it (tested) |
| **Suggestions never duplicated; ended experiments never restarted** | Real problems found while running (D-036, D-040) | tests in `tests/phase9/` |
| **Synthetic citizens and real people never share an experiment** | Mixing would make both meaningless | Calibration environment for humans only; synthetic identifiers refused there (tested) |
| **Generic scenarios as data** | Any A/B idea, not only the chai stall | QuickRecharge ran live: 8 of 8 decided, 0 errors (D-037) |

## 6. What FlagTown adds to Flagsmith, feature by feature

| Flagsmith feature | Used for | File |
|---|---|---|
| Multivariate flag with labelled variations | the two menus | `flags/provision.py` |
| Identities with traits | every citizen | `flags/sdk_gateway.py` |
| `get_experiment_flag` | assignment and exposure in one call | `sim/engine.py` |
| `track_event` | the purchase, with its ₹ value | `sim/engine.py` |
| Segments and a segment override | budget students, slow network, Hindi readers; Hindi menu | `flags/provision.py`, `sim/segments.py` |
| Experiments, metrics, results API | the official result | `flags/provision.py`, `mayor/results.py` |
| Three environments | Development (testing), Production (official), Calibration (people) | `config.py` |
| CLI and Admin API | provisioning; the Mayor's approved changes | `flags/cli_runner.py`, `flags/admin.py`, `mayor/executor.py` |

## 7. Measured numbers

| What | Number | Source |
|---|---|---|
| Official run size | **400 citizens**, each a new Flagsmith identity | EXPERIMENT.md; Run 11's `run.json` |
| Official run errors | **0** at 368 of 400 decided (final figure in [RESULTS.md](RESULTS.md)) | Run 11's stored decisions |
| AI tokens per citizen | **about 890** (Gemini 3.5 flash lite) | Run 11: 327,852 tokens for 368 decisions |
| Cost of the official run | **$0**: Gemini free tier | provider: free tier |
| Second scenario live | **8 of 8 decided, 0 errors**; every event delivered | Run 5's `run.json` (D-037) |
| Gemini check before freezing | **16 of 16 decided, 0 errors**; Hindi readers answered in English | Run 8 (D-040) |
| Groq's free limit | **200,000 tokens a day** per model, about 200 citizens | Groq's own 429 message (D-040) |
| Time for the Mayor's report and suggestions | **2.2 to 2.6 seconds** | `mayor.brief duration_s` in the server log |
| The same by hand | **about 45 minutes**, an *estimate* | D-027 |
| Offline tests | **575 passed** (+1 allowed skip), plus **57** UI tests | `make test`, `make ui-check` |
| Phase gates | 0 to 6 passed; 7 to 9 close with the official result | [docs/gates/](gates/), PROGRESS.md |
| Code | about **12,000** lines of backend Python, **4,000** of UI TypeScript | `wc -l` |
| Decisions logged | **42** | DECISIONS.md |

## 8. Honest record of what went wrong

FlagTown set aside three Production runs rather than use a flawed one:

| Run | What happened | What changed |
|---|---|---|
| Run 6 | Groq's free daily limit stopped it at 156 of 400 | Switched to Gemini; re-registered before the new run (D-040) |
| Run 9 | Started before the old experiment was ended, then lost its network | Ended the old experiment; set aside (D-042) |
| Run 10 | Started before the new experiment existed: everyone was turned away | A Production run now refuses to start without an open experiment (D-042) |

None of their per-variant results were looked at or used. Run 11 is the official run.

## 9. How it scales

| Lever | Today | How to grow it |
|---|---|---|
| Citizens per run | 400 (persona file) | `flagtown personas generate` makes more; the engine has no fixed limit |
| Speed | FlagTown paces itself at 15 AI requests a minute (`LLM_MAX_RPM`, set for Gemini's free tier), about **900 citizens an hour** | a paid tier, or several keys (`LLM_API_KEY_2`, `_3`, failover built in, D-017) |
| Cost | $0 on free tiers; about 890 tokens per citizen | linear: 400 citizens ≈ 360,000 tokens |
| New tests | 2 files per scenario, 0 code changes | the scenario format (D-030) |
| More pages | layouts are "a featured item plus ordered sections" | new layouts need renderer code |
| Team use | one server, SQLite | Postgres via `DATABASE_URL`, Docker image provided |
| Real users | Calibration page with a tunnel | deploy the Docker image ([DEPLOY.md](DEPLOY.md)) |

## 10. Limits, stated plainly

- AI citizens are **directional, not proof**. They may act more "rationally" than people, and
  share one model's habits. Calibration with real people checks the direction.
- A result in FlagTown says "this layout probably helps, and here's why", not "this layout
  converts X% better in the real world".
- The free AI tiers set the pace; the numbers above are for free tiers.
- Personas are generated from a fixed seed, with names assigned independently of every other
  trait (tested), to avoid stereotypes.

## 11. Where to look

| Question | File |
|---|---|
| How do I run it? | [RUNBOOK.md](RUNBOOK.md) |
| What was the experiment? | [EXPERIMENT.md](EXPERIMENT.md) |
| What did it find? | [RESULTS.md](RESULTS.md) |
| How is it built? | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Why each choice? | [DECISIONS.md](DECISIONS.md) |
| What can the API do? | [API.md](API.md) |
| What did a person have to set up? | [MANUAL_SETUP.md](MANUAL_SETUP.md) |
| Which AI tools were used? | [AI_TOOLS.md](AI_TOOLS.md) |
