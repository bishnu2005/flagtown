# FlagTown — Decisions

Format: `## D-xxx <title> — <date time IST>` → Context / Decision / Why / Consequences.

## D-001 The brief lives verbatim in CLAUDE.md — 2026-11-27 16:48 IST
- **Context:** A1 asks for persistent memory across sessions, and A9 asks for a resume path.
- **Decision:** The full brief (preamble + Parts A–E) is saved verbatim to `./CLAUDE.md`. `PROGRESS.md` (D1 format) and `docs/gates/` are the resume trail.
- **Why:** A new session can pick up with "Read CLAUDE.md, PROGRESS.md and docs/gates/, then continue with the next phase whose gate hasn't passed."
- **Consequences:** `CLAUDE.md` is never edited to change the spec. Deviations are recorded here instead.

## D-002 Flagsmith CLI = the v2 Go binary from Flagsmith's Homebrew tap — 2026-11-27 16:48 IST
- **Context:** A4 says verify every CLI command before using it. Two different tools are called "Flagsmith CLI": the old npm `flagsmith-cli` 0.2.3 ("fetch Flagsmith flags and output them to a file") and the new `Flagsmith/flagsmith-cli` repo ("The next-generation Flagsmith command-line interface").
- **Decision:** Install the new CLI with `brew install Flagsmith/tap/flagsmith`. Verified through the GitHub API on 2026-11-27: the tap `Flagsmith/homebrew-tap` contains `Casks/flagsmith.rb` (a GoReleaser-generated **cask**, v2.0.0, with a `darwin_arm64` archive). The latest release is v2.0.0 (2026-08-21), and the repo README gives the same install command.
- **What the README documents** (to re-check with `flagsmith <cmd> --help` after installing, in Phase 1):
  - `flag list|get|update|enable|disable|delete`. `flag update` supports `--enable/--disable`, `--value`, and `--weight <key|id>=<pct>` for multivariate re-weighting, plus `--segment`/`--identifier` targeting.
  - `feature list|get|create|update|delete` (`create` takes `--variants`) and `feature variant list|add|update|delete`.
  - `segment list|get|create|update|delete`, plus `environment …`, `project …` and `organisation …`.
  - `evaluate [feature] --identity --trait k=v`, `config`, `api <path>` (curl-like, `--sdk` for the SDK API), and `--json` / `--jq` for machine-readable output.
  - Auth: `flagsmith login` (browser OAuth with PKCE, stored in the keyring), `flagsmith auth status`, `flagsmith auth token`. Static credentials: `FLAGSMITH_API_KEY` (Admin API) and `FLAGSMITH_ENVIRONMENT_KEY` (SDK). Self-hosted only: `--api-url` / `FLAGSMITH_API_URL`.
  - Changing flags needs Flagsmith 2.263.0 or newer (SaaS should be current; check in Phase 1).
- **Gap:** the README lists **no experiment commands**, so reading experiment results through the CLI isn't documented. Phase 6 checks the Admin API (directly or via `flagsmith api`). If no endpoint exists, we use the B15 fallback: `POST /api/runs/{id}/flagsmith-result` plus `flagtown results record`.
- **Why:** This is the CLI the hackathon recommends, and it covers toggle, value, variant and feature creation, which are the Mayor's proposal kinds.
- **Consequences:** The Mayor executor passes our `FLAGSMITH_ADMIN_API_KEY` to the CLI as `FLAGSMITH_API_KEY` in the subprocess env. Our `.env` has `FLAGSMITH_API_URL=` (blank), and the CLI reads that variable too, so the executor must drop it from the subprocess env when it's blank. The cask's preflight removes the macOS quarantine attribute from the binary (standard for GoReleaser casks).

## D-003 Python SDK signatures, preliminary check from GitHub source — 2026-11-27 16:48 IST
- **Context:** B8 lists SDK facts to verify. This check reads `flagsmith/flagsmith.py` on the `main` branch of `Flagsmith/flagsmith-python-client`, before anything is installed. PyPI's latest `flagsmith` is 6.7.0 (2026-11-23, Python >=3.10). Phase 1 re-verifies against the **installed, pinned** version with `inspect.signature`.
- **Findings:**
  - `get_experiment_flag(feature_name, identifier, traits=None)` **accepts traits**. B8 expected no traits parameter, so the source wins (A4). It raises `ValueError` unless `enable_events=True`. It sends the exposure only when the flag exists, is enabled, the identity is in a running experiment (`flag.experiment.in_experiment`) and has a variant (`flag.variant`). Otherwise it logs at debug level and sends nothing. The exposure value is `flag.variant`, with metadata `{"experiment_id": flag.experiment.id}`.
  - `track_event(event, identifier=None, value=None, traits=None, metadata=None)`. Event names starting with `$` are reserved.
  - `track_exposure_event(feature_name, identifier=None, value=None, traits=None, metadata=None)`. Not needed (B8).
  - `flush_events()` blocks until each tracked event is delivered, dropped, or kept for the next send.
  - `close(timeout_seconds=…)` stops background work and sends buffered events. Per the docstring, the client doesn't close itself at exit, so buffered events are lost unless we call it.
  - `get_identity_flags(identifier, traits=None, *, transient=False)` and `get_identity_segments(identifier, traits=None)`. The second is the likely tool for the Phase 2 live segment-mirror check.
  - `EventProcessorConfig` is imported inside the SDK from `flagsmith.analytics`. The public import path gets confirmed in Phase 1.
- **Decision (provisional):** Pass traits directly to `get_experiment_flag`, so no separate `get_identity_flags` call is needed, if Phase 1 confirms this on the installed version. Map the SDK's four skip reasons (not found / disabled / not in a running experiment / no variant) to `citizen.excluded` reasons.
- **Why:** One fewer API call per citizen, and exclusion reasons that match the SDK's own logic.
- **Open for Phase 1:** whether `flag.variant` holds the variation's **label** or its value; how the identity's `in_experiment` is decided; and the `DEFAULT_EVENTS_CLOSE_TIMEOUT_SECONDS` value.
- **Consequences:** `SdkGateway` must always build the client with `enable_events=True` and must call `flush_events()`/`close()` at run end and on shutdown.
- **Update 2026-11-27 17:05 IST, confirmed on the installed `flagsmith==6.7.0`** with `inspect.signature`:
  - `get_experiment_flag(feature_name, identifier, traits=None)`
  - `track_event(event, identifier=None, value=None, traits=None, metadata=None)`
  - `flush_events()` and `close(timeout_seconds=5)`
  - `from flagsmith import EventProcessorConfig` works. Its fields are `events_api_url='https://events.api.flagsmith.com/'`, `max_buffer_items=1000` and `flush_interval_seconds=10.0`.
  - Still open for Phase 1: whether `flag.variant` holds the label or the value.

## D-004 Toolchain: reuse what's installed, add only what's missing (proposed, awaiting approval) — 2026-11-27 16:48 IST
- **Context:** Mac check on 2026-11-27: arm64, macOS 27.0.1, Command Line Tools present, Homebrew 7.0.16, Apple git 2.54.0, gh 2.106.0 (logged in), node 26.10.0, GNU Make 3.81, Docker 29.4.0 (OrbStack). Missing: uv, cloudflared, websocat, the Flagsmith CLI and Ollama.
- **Decision (proposed):** `brew install uv cloudflared websocat`, then `brew install Flagsmith/tap/flagsmith`, then `uv python install 3.12`. Don't reinstall git, gh or node through brew. Skip Ollama, because Groq/OpenRouter are the planned providers.
- **Why:** Fewer moving parts. The Apple git and brew node versions on this Mac are current.
- **Consequences:** Python comes only from uv (`.python-version` = 3.12). Docker is available, so the Phase 8 image-build check can run.
- **Update 2026-11-27 17:00 IST: approved (`go`) and installed.** uv 0.13.10, cloudflared 2026.11.2, websocat 1.14.2, Flagsmith CLI v2.0.0 (cask) and Python 3.12.16 (through uv). Brew ran with `HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK=1`, so nothing else on the Mac was upgraded. No `sudo`.

## D-005 The secret scanner matches key shapes, not bare prefixes — 2026-11-27 17:15 IST
- **Context:** A5 lists patterns "such as `ser\.`, `sk-`, `gsk_`, `Api-Key`, `Token `". Those bare strings also appear as plain text in `CLAUDE.md` and `.env.example` (e.g. "server-side keys look like ser.xxxxx"), so a bare-prefix scanner would fail on the brief itself.
- **Decision:** `scripts/secret_scan.py` (standard library only) matches a prefix **plus a long run of key characters**: `ser.` + 16 or more, `sk-` + 20 or more, `gsk_` + 20 or more, `Api-Key`/`Token`/`Bearer` + a long credential, GitHub/AWS tokens and private-key headers. It also flags `NAME=value` lines for our secret variables when the value looks real, and any `.env` file that is staged, unignored or in history. Modes: `--staged` (pre-commit hook), `--tree` and `--history` (every gate). Findings print masked.
- **Why:** It catches every real key, keeps false positives at zero, and needs no allowlist.
- **Consequences:** Tests build their fake keys at runtime, so no test file ever holds a key-shaped string. The hook is installed by `make setup` (`core.hooksPath=scripts/hooks`).

## D-006 Config: `.env.example` is the single source of defaults — 2026-11-27 17:15 IST
- **Context:** B7 says "fail fast with a clear message on missing values".
- **Decision:** Every key with a value in `.env.example` is **required**, with no hidden code default. Keys that are blank in `.env.example` (secrets, project id, model) are optional at load time and get checked by the feature that uses them. Blank (`KEY=`) means "not set". `$FLAGTOWN_ENV_FILE` can point to another env file (tests use this). `STALL_ENVIRONMENT` accepts only `development` or `calibration`, never `production` (B16 + A6). Secrets are `SecretStr`, so they never print.
- **Why:** One place to read defaults. A missing line fails with "missing X: copy it from .env.example".
- **Consequences:** A setting added later must also go into `.env.example`. A test enforces the two stay in sync.

## D-007 Gate rules on top of A2.1 — 2026-11-27 17:15 IST
- **Decision:**
  1. When everything automated and live passes but human checks are waiting, the headline reads **PENDING** (not FAIL), and the exit code is still non-zero.
  2. A skipped offline test **FAILS** unless `gates.yaml` lists it under `allow_skip` with a reason (Phase 8's Docker check is the expected use).
  3. The gate fingerprints `backend/`, `tests/`, `scripts/`, `pyproject.toml`, `uv.lock`, `Makefile` and `.env.example` before and after it runs, and fails if any of them changed.
  4. The "attempt k/3" counter lives in the git-ignored `.gate_state/`.
  5. Gate 7's checks read the official run's files, so they're marked **live-required**, run against the real Production run, and fail if it's missing.
- **Why:** It enforces "never weaken or skip" mechanically. Rule 5 keeps fresh-clone regression runs (Gate 9) from depending on git-ignored `runs/`.
- **Consequences:** `gates.yaml` already holds every phase's checks from Part C. Any later change to it gets an entry here.

## D-008 Dev server, logging and an early offline `doctor` — 2026-11-27 17:15 IST
- **Decision:**
  - `make dev` runs `flagtown serve --reload`, which is uvicorn in factory mode. Reload watches only `backend/flagtown`, so writes to `runs/` or `data/` never restart a running simulation.
  - `serve` refuses to start if the port already has a listener. On macOS a second server can bind the same port and quietly split the traffic, which is exactly the OrbStack case on port 8000.
  - Logging goes through structlog: console output in development, JSON in production. Uvicorn and Flagsmith SDK logs go through the same formatter, and key-shaped strings get masked. The `flagsmith` logger is at DEBUG in development (B8).
  - `flagtown doctor --offline` (config, masked keys, tools, `.env` ignored, port) is built now, so manual tasks can be checked against it. Live `--env` checks arrive in Phase 1.
- **Why:** Safe reloads, honest port errors and readable output.
- **Consequences:** The lifespan shutdown hook (`flagtown.shutdown_complete`) is where Phase 1 flushes and closes the SDK clients. The Gate 0 `make dev` test already proves the hook runs on Ctrl-C.

## D-009 Pinned dependencies — 2026-11-27 17:15 IST
- **Decision:** Exact pins (`uv add --bounds exact`), with `uv.lock` committed. Runtime: fastapi 0.165.0, uvicorn[standard] 0.54.0, pydantic 2.14.4, pydantic-settings 2.16.3, flagsmith 6.7.0, openai 3.60.0, sqlmodel 0.0.50, httpx 0.29.0, tenacity 9.2.1, jinja2 3.1.6, typer 0.29.3, rich 15.0.0, structlog 26.1.0, pyyaml 6.0.4. Dev: pytest 9.2.0, pytest-asyncio 1.5.0, respx 0.23.1, ruff 0.17.6. Build backend: hatchling, packaging `backend/flagtown` as `flagtown`.
- **Why:** B5 says to pin, and the pre-registered run must be reproducible.

## D-010 Port 8000: stop the other project's container while we work — 2026-11-27 17:15 IST
- **Context:** The OrbStack container `vendor-risk-platform-backend-1` (another project) published `0.0.0.0:8000`, and B5 says to use port 8000.
- **Decision:** At the user's request, the container was stopped with `docker stop vendor-risk-platform-backend-1`. FlagTown keeps port 8000. Restart the container after the hackathon with `docker start vendor-risk-platform-backend-1`.
- **Why:** Every spec command (`websocat ws://127.0.0.1:8000/…`, the cloudflared tunnel) stays exactly as written.
- **Consequences:** If the container starts again (e.g. OrbStack restarts it), `make dev` and `make doctor` report that port 8000 is in use by another program, and nothing gets split silently.

## D-011 No AI co-author line in commits; gate tags are annotated — 2026-11-27 17:35 IST
- **Context:** The first commit carried a `Co-Authored-By: Claude` trailer, so GitHub listed Claude as a contributor, which the user doesn't want. Separately, A2 step 7 says `git tag phase-N-passed` and then `git push --follow-tags`, but `--follow-tags` only pushes **annotated** tags, so a plain tag would never reach GitHub.
- **Decision:** Commits carry no AI attribution line. AI use is disclosed in `docs/AI_TOOLS.md` (B2). With the user's explicit approval in chat (an exception to A5's no-force-push rule, for this one commit only), the first commit's **message** was rewritten (`6544591` → `1878c50`, identical files) and pushed with `--force-with-lease=main:6544591`. Gate tags are created with `git tag -a phase-N-passed -m "..."`, so `git push --follow-tags` really pushes them.
- **Why:** It's the user's choice for the repo's contributor list, and it keeps the A2 tag step doing what it's meant to do.
- **Consequences:** No more history rewrites unless the user asks again. The phase tags show up on GitHub.

## D-012 Flagsmith Experimentation facts, from the docs and Flagsmith's source — 2026-11-27 19:02 IST
- **Context:** A4 says verify everything. Read on 2026-11-27: the docs pages `experimentation/*` (including Flagsmith's own "Set up an experiment with a coding agent" prompt), `management-api/authentication` and `segment-rule-operators`; Flagsmith's source (`api/environments/urls.py`, `api/experimentation/views.py`, `api/features/multivariate/serializers.py`); and the installed SDK 6.7.0 source.
- **Findings:**
  - **Variation keys:** a variation's dashboard "label" is its **`key`** in the API/CLI. "Every variation needs a key: one without a key records no exposures." Also, "`control` is reserved for the flag's own value", so our control's Flagsmith key is `control`, not `a_la_carte` as B3 had it. The docs win (A4). FlagTown names variants by the flag **value** (`a_la_carte` / `combo_first`) and stores Flagsmith's key next to it (`variant_key`).
  - **Warehouse:** Environment Settings › Warehouse › Flagsmith › Enable. It shows "Pending Connection" until the first event is processed, which can take up to a few hours. It has to exist before an experiment can be created.
  - **Metrics:** defined per environment, with `aggregation: occurrence` and `direction: up`. The event name must match exactly, and is case-sensitive.
  - **Experiments:**
    - Created through a 4-step wizard, or `POST environments/<key>/experiments/`.
    - Actions: `start`, `pause`, `complete` (which chooses control, a variant or off, and that choice becomes the environment default), `rollout` (PATCH), `exposures` (+ `exposures/refresh`) and `results` (+ `results/refresh`, rate-limited).
    - The flag is locked while the experiment runs.
  - **Results:** a variation shows "Collecting data" until it has 50 or more identities (and, for occurrence metrics, 5 or more conversions). The **Exposures** panel charts enrolment counts per variation; it doesn't list identities.
  - **Admin API:** auth header `Authorization: Api-Key <key>`, created under Organisation Settings → **API Access** → Create API Key. Base URL `https://api.flagsmith.com/`. Environments are listed with `environments/?project=<id>`, and per-environment routes use the environment's **client-side** key.
  - **SDK:** `get_identity_segments` needs local evaluation. The default SDK URL is `https://edge.api.flagsmith.com/api/v1/`.
- **Consequences:**
  - B15: official results come from `experiments/<id>/results/` (`source: "flagsmith_api"`). `set_winner_value` maps to the documented `complete` action, which ends the experiment and sets the winner in one call. Both still wait for human approval.
  - H1 (Gate 1) can only show counts, so the smoke test saves its 3 identifiers to `docs/gates/phase-1-smoke.json` for matching.
  - 400 citizens clear the 50-per-variation floor easily.

## D-013 Development setup through the Flagsmith CLI (`flagtown provision`) — 2026-11-27 19:02 IST
- **Context:** MT-06, MT-08, MT-09 and MT-10 were dashboard tasks. Flagsmith's own coding-agent guide does them with the CLI, and at 18:50 the user chose "Me, via the Flagsmith CLI".
- **Decision:** `uv run flagtown provision --env <env> [--dry-run]` reads the current state, then runs only the missing steps, echoing each exact command:
  - `feature create`, then `feature variant add --key combo_first --weight 0`
  - `segment create --rules` (two-level rule tree; operators `EQUAL`, `LESS_THAN_INCLUSIVE`, `IN`)
  - `flag update stall_menu_language --segment hindi_readers --value hi --enable` (this environment only)
  - `flagsmith api … experiment-metrics/`, then `… experiments/` and `…/start/`

  Production refuses to run without `--confirm-environment production` **and** the user's typed approval in chat (A5). Features and segments are project-wide, so they also appear in Production and Calibration with their defaults. The user is asked about that explicitly before the first real run.
- **Why:** It's faster, it can be repeated exactly for Production (Phase 7) and Calibration (Phase 8), and it puts the CLI to real work (Track 02).
- **Consequences:** The user's manual tasks are now MT-03, 04, 05, 07, 11 and 12. Every command that ran gets logged in `docs/MANUAL_SETUP.md`.
- **Approval, 2026-11-27 19:05 IST:** the user replied "Yes, provision" in chat. That approves creating the project-wide flags and segments, accepting their default states in Production and Calibration (`stall_menu_layout` on as `a_la_carte`, banner off, language `en`). It doesn't cover any Production experiment, metric or override. Those still need typed approval in Phase 7.

## D-014 What `doctor --env` checks, and how — 2026-11-27 19:02 IST
- **Decision:** `doctor --env development` checks, in order:
  - keys and CLI login
  - the project and environment
  - the three flags, including that every variation has a key
  - the segments, the metric, the running experiment and the warehouse
  - that the server key belongs to this environment (the environment document's `api_key` must equal the Admin API's)
  - the environment defaults
  - segment membership for 3 boundary test identities (budget 40 is in `budget_students`, 41 is not)
  - the Hindi override
  - an LLM ping (`GET /models`, which must contain `LLM_MODEL`)

  Segment membership comes from **Flagsmith's own engine**, through a separate local-evaluation client with events off. The experiment client stays remote-only (B8). The override check uses transient identities. None of the probes record an exposure or an event.
- **Why:** "segments evaluate correctly for 3 test identities" needs Flagsmith's answer, not ours, and `get_identity_segments` only works with local evaluation.
- **Consequences:** The doctor exits 1 on any ❌ and names the fix. A warehouse that exists but still shows "pending" counts as ✅, because Flagsmith processes the first event on its own schedule.

## D-015 Gateway design — 2026-11-27 19:02 IST
- **Decision:** The `FlagsmithGateway` Protocol has async methods named after the SDK's: `get_identity_flags`, `get_experiment_flag`, `track_event`, `get_environment_flags`, `flush` and `close`.
  - `SdkGateway` runs each SDK call through `asyncio.to_thread`. `get_experiment_flag` carries the traits (D-003), so a single call both sets the traits and records the exposure. `get_identity_flags` reads the language and banner without recording an exposure.
  - The SDK's four skip reasons (not found, disabled, not in a running experiment, no variant), plus "unknown value", become `citizen.excluded` reasons.
  - `GatewayRegistry` keeps one client per environment. On app shutdown it flushes and then closes each one.
  - `FakeGateway` buckets with sha256, keeps the first exposure per identity, counts a conversion only after an exposure, and mirrors the Hindi override.
- **Why:** The engine can be tested offline against exactly the behaviour the real SDK has.
- **LLM provider:** Groq, the user's choice at 18:50. The model gets picked from Groq's live `GET /models` list once the key is in, and is recorded here.

## D-016 No dropped events: deliver each event before the next — 2026-11-27 19:45 IST
- **Context:** The first live smoke run logged `Event buffer was full: dropped the 4 oldest events`. The SDK's `max_buffer_items` (`FLAGSMITH_EVENTS_MAX_BUFFER=1`, B7) is a **hard cap**: an event that arrives while the previous batch is still being posted pushes the oldest one out, and it's lost. Flagsmith's docs recommend 1 for slow scripts, but our bursts are faster than that.
- **Decision:** `SdkGateway` wraps each event-producing call (`get_experiment_flag`, `track_event`) in a lock, then waits on `flush_events()` before the next event can be tracked. The B7 value stays at 1, so no spec or test changed. A new offline test pins the order (call → flush → call → flush).
- **Why:** A lost exposure or conversion would bias the experiment silently. That's worse than a few hundred milliseconds per event.
- **Consequences:** Flagsmith calls happen one at a time within an environment. That's fine, because the LLM (30 RPM) is the bottleneck, not Flagsmith. The live smoke run with this fix delivered all 6 events with no SDK warnings.

## D-017 LLM budget, key failover and provider fallback (to build in Phase 4) — 2026-11-27 19:55 IST
- **Context:** The user doesn't want a free-tier limit to kill a run. They plan to supply several Groq keys (theirs plus a teammate's), and possibly a Gemini key.
- **Decision (Phase 4):**
  1. Every call records the real tokens used. A run estimates its total cost first and refuses to start if that won't fit in `LLM_DAILY_TOKEN_BUDGET`, or in the limits the provider reports.
  2. An ordered list of keys for the **same provider and model**. On a quota or rate-limit error the next key continues, and the switch gets logged.
  3. A second **provider** (e.g. Gemini, if its OpenAI-compatible endpoint checks out) is allowed for dev and test runs only. The official, pre-registered run is pinned to one provider and model (A6). If every key is exhausted, that run **pauses** and resumes later on the same model. It never switches.
  4. Compact prompts, with `max_tokens` around 200. Tests use the mock provider, and the demo uses replay, so neither spends tokens.
- **Caution given to the user:** keys from separate accounts that one person creates just to get more free quota may breach the provider's terms. The user decides; the code just reads the keys in `.env`.
- **Consequences:** new optional settings get added to `.env.example`. The secret scanner learns the new variable names.

## D-018 Generic engine, one shipped scenario — 2026-11-27 19:55 IST
- **Context:** The user wants FlagTown usable for any business experiment (checkout, personalised learning…), not only the chai stall.
- **Decision:** The engine stays scenario-agnostic. Catalog, renderer, persona traits, prompt context and metric go behind a `Scenario` interface (Phases 2–4). Kulhad Corner is scenario #1 and the only one shipped for the hackathon. More scenarios are a post-deadline stretch, documented in the README as "add your own".
- **Why:** It keeps the deadline safe while making the general claim true in the code's structure.

## D-019 Citizen model: qwen/qwen3.8-27b on Groq — 2026-11-27 20:05 IST
- **Context:** The user's Groq key can use these chat models: `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b` and `allam-2-7b`. Each candidate got one identical JSON-mode test call.
- **Evidence:**
  - `qwen/qwen3.8-27b`: valid JSON, 114 tokens, 440 ms.
  - `openai/gpt-oss-20b`: valid JSON, 292 tokens, of which 93 were hidden reasoning tokens, 816 ms.
- **Limits Groq reports for this key** (`x-ratelimit-*` headers): 1,000 requests per day and 8,000 tokens per minute.
- **Decision:** `LLM_MODEL=qwen/qwen3.8-27b`. Phase 4 re-checks JSON-mode reliability over 20 citizens before the model gets frozen in EXPERIMENT.md.
- **Consequences:** Tokens per minute is the real limit, so Phase 4's rate limiter must be token-aware, not just RPM. At about 600 tokens per citizen that's around 13 citizens a minute, so about 30 minutes for 400. 1,000 requests a day covers one 400-citizen run plus repairs, per key.

## D-020 Citizens: exact quotas, sensible correlations, independent names — 2026-11-27 21:00 IST
- **Decision:** Categorical traits use exact quotas, so the targets are met by construction (Hindi 30%, coffee 15%…).
  - Age follows occupation (students 16–24, retirees 58–75).
  - The budget band comes from an occupation "affluence" rank plus noise (40% ≤ ₹40, 35% ₹41–80, 25% > ₹80), skewed low within each band.
  - Price sensitivity follows budget, and network follows device.
  - Names come from a separate seeded stream: chi-square p > 0.01 against both occupation and budget.
  - Seeding is `random.Random(str)` (SHA-512), so the same file comes out in any process.
  - `data/personas.v1.json` sha256 starts `c8a45c9e4a56cdcf`.
- **Menu (B10):** both variants share identical items and prices, and the combo is ₹30 = ₹15 + ₹15. Only order and prominence differ, and the load note depends only on the network. 8 golden snapshots pin the text.
- **Test fix, disclosed:** the chi-square helper in `tests/phase2/test_personas.py` divided by `log(0)` when the statistic was exactly 0. It now returns p = 1 there. No assertion changed.
- **Live:** Flagsmith's engine matched our segment mirror for 9 identities, including the 40/41 boundary and case-sensitive mismatches.

## D-021 Phases 4–6 run back to back; human checks batched — 2026-11-27 21:25 IST
- **Context:** When confirming Gate 3 H1, the user wrote: through Phase 6, don't ask questions and do it on your own. Be strict with tests, wait only for anything sensitive, and continue with everything else.
- **Decision:**
  - Phases 4, 5 and 6 start one after another without waiting for "proceed".
  - Each gate still runs in full: lint, every offline test from Phase 0 on, required live checks and the secret scan. A failing gate is fixed before moving on, and tests are never loosened.
  - Human checks (Phase 4 H1/H2, Phase 5 H1, Phase 6 H1) can't be confirmed for the user. Their evidence is prepared, and they're presented together after Phase 6. Until then those gates show **PENDING** (automated and live checks all pass), and their phase commits are marked as such. The `phase-N-passed` tags wait for the confirmations.
  - Still a hard stop: Production, secrets, anything that costs money, and irreversible actions.
- **Live checks that needed a human hand:** Gate 5's banner flip is done by the live test itself through the Flagsmith CLI (a Development change, logged here). The user can still do the dashboard toggle for H1 later.

## D-022 LLM calls go straight over httpx; the `openai` package is removed — 2026-11-27 21:41 IST
- **Context:** Gate 4 requires respx-mocked LLM tests. `openai` 3.60.0 doesn't send its requests through `httpx`: its `AsyncHttpxClientWrapper` sits on a separate `httpx2` transport (`httpx2.AsyncHTTPTransport`). respx only patches `httpx`, so every mocked call failed with `APIConnectionError`. The spec (B5) lists the openai SDK, but its own Gate 4 can't be met with it, so this is a logged deviation.
- **Decision:**
  - `LLMClient` speaks the OpenAI-compatible protocol itself. It sends `POST {LLM_BASE_URL}/chat/completions` with `Authorization: Bearer <key>` and a JSON body with `model`, `messages`, `temperature`, `max_tokens` and `response_format: {"type": "json_object"}`. Groq, OpenRouter and Ollama all accept that. It then reads `choices[0].message.content` and `usage` itself.
  - Each key gets one `httpx.AsyncClient`, with timeout `LLM_TIMEOUT_S`.
  - Status handling:
    - **429:** retried after `retry-after-ms` / `Retry-After`. If that wait is over 60 s, the key's allowance is treated as used up and the next key takes over (D-017).
    - **5xx, timeouts, connection errors, malformed bodies:** retried with exponential backoff plus jitter, 4 attempts at most (tenacity).
    - **Any other 4xx** (bad request, bad key, unknown model): fails at once, since retrying can't help.
  - `openai` is removed from `pyproject.toml`, because nothing else used it. That also drops `httpx2`, `jiter`, `sniffio` and `truststore` from the lock.
- **Why:** one plain HTTP call that's easy to read and fully testable with respx. The wire format is the same as before, and no behaviour changes for the provider.
- **Consequences:**
  - The httpx clients and the concurrency semaphore belong to the running event loop. A new loop (a second `asyncio.run` in tests or the CLI) gets fresh ones.
  - `RunManager.shutdown()` closes the LLM client, and `flagtown run` calls it on exit.

## D-023 citizen-v1 prompt: one word changed, and the user-message layout — 2026-11-27 21:41 IST
- **Context:** B11 gives the system prompt's intent and the output schema. Personas include desktop users, so "opened … on their phone" would contradict the `device` trait for them.
- **Decision:**
  - The system prompt is the brief's text with one change: "on their phone" became **"on their device"**.
  - The user message is built in this order:
    1. the persona card, in natural language, from traits only (no segment names, no "synthetic", no ids);
    2. the page snapshot, verbatim, between `---` lines;
    3. an item legend (`id = name`, alphabetical, marked as not part of the page);
    4. the JSON schema with the 16 reason tags.
  - The file `agents/prompts/citizen_v1.md` holds both parts, and its sha256 covers the whole file.
- **Why:** the model has to answer with catalog ids, so it needs the id list. That list is alphabetical and identical for both menus, so it gives no hint that follows either layout. Tests check that the prompt is byte-identical across variants except for the snapshot, and that it contains none of the banned words.
- **Consequences:** this is the text that gets frozen (version `citizen-v1` + sha256) in `docs/EXPERIMENT.md` before Phase 7. Any later change means `citizen-v2` and a new run.

## D-024 Budget stated as a hard limit; a render fingerprint; over-budget carts measured — 2026-11-27 21:44 IST
- **Context:** One live smoke decision (citizen c0042, ₹27) called the ₹30 combo "too expensive", then added chai ₹15 + samosa ₹15, also ₹30. That's an arithmetic slip against the persona's own budget. Separately, `CitizenPrompt.sha256` hashes the prompt file only, so the persona card and the item legend, which are built in code, could change after pre-registration without the frozen hash noticing.
- **Decision:**
  1. **Persona card:** the budget line now reads "You have ₹N to spend right now and can't go over that." The price-sensitivity phrases became their own sentences. The change is made before pre-registration, is the same for both menus, comes from the trait itself, and wasn't prompted by any comparison of variants. The combo still costs exactly what its parts cost, so the limit treats both menus the same way.
  2. **Render fingerprint:** `prompt_render_sha256` is the sha256 of every message all 400 citizens would get, for both variants (each citizen's own language and network, banner off). It goes into `run.json`. Resuming a paused run requires it to match, and a missing record counts as a mismatch. Phase 7 freezes it in `docs/EXPERIMENT.md` alongside `prompt_sha256`.
  3. **Over-budget carts are measured, never corrected.** A6 says decisions come only from the LLM, so the server doesn't reject or repair a cart that exceeds the budget. Phase 5 stats report the over-budget cart count per variant as a data-quality figure. The Phase 4 evidence file flags each one.
- **Consequences:** if a run's citizens overspend often, that's reported as a limitation of LLM citizens and not hidden.

## D-025 Phase 5 API, world flags and sample — 2026-11-27 22:10 IST
- **World poller only during runs.** Each run polls its environment's flags every `WORLD_POLL_INTERVAL_S` (3 s) and stops when the run ends. A server that polled while idle would make about 29,000 Flagsmith requests a day per environment.
  - `GET /api/world` serves the active run's poller state. With no run active, it does one read, cached for one interval.
  - `flagtown world watch` runs the same poller from the terminal. That's for the Gate 5 human check, and it spends no LLM tokens.
  - Banner changes become `world.flags_changed` events, and go into `run.json` (`world.initial`, `world.changes`). A change outside Development logs `world.banner_changed_outside_development`. Gate 7 can check the official run had none.
  - Citizens still read the banner from their own identity flags, so the page they decide on is exactly what Flagsmith served them.
- **Gate 5 live check:**
  - A real Development run with a no-LLM stub decider (every citizen leaves). The test flips `stall_festival_banner` through `flagsmith flag update <flag> --enable|--disable --yes` (verified with `--help`), waits up to 10 s for the event on the run's stream, then reverts and waits again.
  - Production toggles through this helper raise `IntegrityError` unless the caller has typed approval (A5).
  - The run's database and recording go to a temp folder.
- **Storefront API and A6:**
  - `/api/stall/menu` and `/api/stall/cart` refuse Production, which is the synthetic-only official experiment.
  - In Calibration they accept only `ft-human-<12 chars>` identifiers, with trait `population=human`.
  - Development accepts any well-formed identifier.
  - A cart for an identity this server hasn't exposed yet records the exposure first, since Flagsmith only counts conversions after one.
  - Cart values always come from the catalog.
- **API shapes:**
  - Lists are pages: `{total, limit, offset, …}`.
  - The decision detail adds `menu`: the menu JSON re-rendered from the stored variant, language and banner, so the UI can draw what the citizen saw without touching Flagsmith.
  - `POST /flagsmith-result` validates the result: conversions ≤ exposures, rates and win probabilities between 0 and 1, low ≤ high, known variants only.
- **Stats:** `quality.over_budget_carts` per variant (D-024).
- **docs/API.md** is generated from the OpenAPI schema plus `core/events.EVENT_TYPES` (`make api-docs`), and Gate 5 diffs it. FastAPI 0.165 keeps included routers as `_IncludedRouter` wrappers, so routes are found by walking `original_router.routes`.
- **Sample:** `samples/demo-run/` is the Phase 4 live Development run `run_20261127-1615_dev_6tlh` (20 real LLM citizens, 164 events). WS replay and `flagtown replay` fall back to `samples/` when `runs/` doesn't have the run, so a fresh clone can replay it.
- **Dev dependency:** `httpx2==2.16.2`, the transport Starlette's TestClient prefers. It used to come in through `openai` (D-022).

## D-026 Mayor agent: facts in code, a checked narrative, exact commands, gated execution — 2026-11-27 22:38 IST
- **Facts (code):**
  - Local-mirror stats per variant, with a Wilson 95% interval per rate and the difference in percentage points.
  - P(combo_first converts better) from Beta(1,1) posteriors, exact and closed-form (no sampling).
  - Segments, top and leave reasons, the felt_pushy guardrail, and over-budget carts (D-024).
  - Up to 3 quotes per variant, picked by fixed rules.
  - The latest official result, with its source.
  - The verdict, decided in code:
    - Flagsmith P(best) ≥ 95% names a winner.
    - Otherwise it's "no clear winner", "official result without inference yet", or "awaiting the official result" plus the local direction.
- **Memo:**
  - A code template fills every table and figure. The LLM (`mayor_v1.md`) writes only verdict, why, caveats and next steps, as JSON.
  - Check 1: every number in the narrative must be a numeric fact, written as is or as a rounding or ×100 form, or a number a citizen quoted. Digits inside ids, hashes or timestamps don't count.
  - Check 2: every number in the whole memo must appear in the facts.
  - Spelled-out quantities ("twice", "thirty", "half") are rejected too.
  - A failing memo is sent back with its reasons, at most 2 more times, then the template sentences replace the narrative. LLM errors fall back the same way.
  - Mock runs always use the template, so they spend no tokens.
- **Narrative fix after the first live memo:** that memo gave combo_first a coffee reason that only a_la_carte leavers had, and talked about pooled counts when there was no official result. No number check can catch slips like these. So `mayor_v1.md` now keeps each menu's reasons to that menu, and mentions Flagsmith's counts only when a result exists. The Mayor prompt isn't frozen. Only the citizen prompt is (A6).
- **Proposals (code, never the LLM):**
  - The command shown is `shlex.join(argv)` of what runs. Credentials travel in environment variables.
  - The client-side environment key is public in Flagsmith's model (browsers use it), so it's shown in commands.
  - `toggle_flag`: Development only. The festival banner, turned the other way from how it ended the run.
  - `create_followup_flag`: 2–3 variants named after the top leave reasons, each at weight 0, the flag off, and no experiment started.
  - `set_winner_value`: Production only, and only with an official winner. It's `flag update stall_menu_layout --weight combo_first=100|0`, run after the experiment has ended (MT-14), because the flag is locked while it runs.
    - This replaces D-012's idea of calling the experiment's `complete` action. That action's request body isn't verified, and the brief has the human end the experiment in the dashboard anyway.
  - A proposal that needs an environment key is skipped, and noted in the facts, when the Admin API isn't configured.
- **Approval:**
  - Only `pending → approved | rejected` and `approved → executed | failed` are allowed.
  - Production needs `confirm_environment` to be exactly `"production"`. Elsewhere, a typed name must match.
  - set_winner_value also needs `experiment_ended: true`. Refusals are HTTP 403, or CLI exit code 3, and are audited.
  - The CLI always asks for the environment name to be typed.
  - Approving and running are separate steps, so `POST /api/mayor/proposals/{id}/execute` is added to B13's table, and dry-run is allowed before approval.
- **Executor:**
  - Runs the Flagsmith CLI first.
  - The Admin API fallback exists only where it was verified: `set_enabled`. These environments use v2 feature versioning, so it does `POST /api/v1/environments/<env id>/features/<feature id>/versions/` with `publish_immediately` and `feature_states_to_update: [{feature_segment: null, enabled, feature_state_value}]`. The value is copied from the live version.
    - Without versioning, it does `PATCH …/featurestates/<id>/`.
    - Verified from Flagsmith's source (`features/versioning/*`) and against Development itself, where the live test read the change back through the SDK in 5.4 s.
  - Other kinds have no fallback: a CLI failure is final for them, and is audited.
  - Every attempt writes an `audit_log` row: dry run, CLI, fallback, refusal, plus a closing `executed` or `failed` row.
- **Official result:**
  - `GET …/experiments/<id>/results/` returns `n` / `sum` per Flagsmith variation key (`control` = a_la_carte), plus `is_final` and `as_of`.
  - `inference` is null below 50 identities per variation, and its fields haven't been seen yet. So `flagtown results fetch` maps `n` → exposures and `sum` → conversions (refusing if sum > n), and keeps the whole payload in `raw`. The probability mapping comes in Phase 7, once real inference values exist.
  - `flagtown results record` (prompts or `--from-json`) and `POST /flagsmith-result` take the dashboard numbers instead.
- **`flagtown import-sample`** rebuilds a committed recording into the DB: decisions from the events, and snapshots re-rendered deterministically. A fresh clone can then brief the sample with no tokens or Flagsmith.
- **Live checks (Development changes, logged):** each live test first turns the festival banner off, then the Mayor's toggle (or the fallback) turns it on, and the test turns it off again.

## D-027 Time saved: the manual baseline is an estimate — 2026-11-27 22:38 IST
- **What's measured:** every brief records its own duration in `facts.mayor.duration_s`, in the log line `mayor.brief`, and in the audit row. That covers facts, narrative and proposals. The first live memo took 1.7 s.
- **Baseline (an estimate, not timed):** about **45 min** to do the same by hand for one run:
  1. Open Flagsmith's Results panel and copy the numbers (≈ 3 min).
  2. Export the decisions and pivot conversions by variant and the three segments (≈ 15 min).
  3. Tally reason tags and leave reasons per variant (≈ 10 min).
  4. Pick representative quotes (≈ 5 min).
  5. Write the memo (≈ 10 min).
  6. Look up the CLI syntax for the follow-up flag and the toggle (≈ 2 min).
  These step times are FlagTown's own judgement, not a measurement of anyone.
- **Consequence:** the README and the demo call it "≈ 45 min by hand (estimated) vs ~2 s". If the user times the manual steps once, the measured figure replaces this one.

## D-028 Realism fixes before pre-registration: persona v2, citizen-v2, budget repair, blind tuning — 2026-11-27 23:15 IST
- **Context:** The user reviewed the first live decisions and asked for variant-neutral realism fixes before anything is frozen. Examples were a citizen with ₹17 who added a ₹30 cart, and "too hungry" said at hunger 2/5.
- **Decisions:**
  1. **One neutral budget repair.** If the catalog-priced cart costs more than `budget_inr`, the citizen gets exactly one message: "That cart costs ₹X but you only have ₹Y. Decide again." plus the usual "Reply with ONLY the JSON object."
     - The wording is the same for both variants. A test checks it's byte-identical.
     - Still over budget afterwards means an `over_budget` error, which is never a decision and sends no event.
     - The engine also turns any over-budget cart from any decider into that error.
     - Repairs and these errors are counted per variant (`quality.budget_repairs`, `quality.over_budget_errors`) and stored per decision (`decisions.repairs_json`, added to older databases by `db.add_missing_columns`).
     - This supersedes D-024 point 3 ("measured, never corrected"). `over_budget_carts` stays for older data.
  2. **Plain-language persona card**, now `citizen-v2`, because the card is part of what citizens read and nothing is frozen yet:
     - Hunger 1–2 is "You're not really hungry", 3 is "You could eat a little something", 4–5 is "You're hungry".
     - The budget line is "You have ₹Y on you and don't like spending all of it."
     - The prompt file moved to `citizen_v2.md`. Its sha256 and the render fingerprint both change. The system prompt and the schema are unchanged.
  3. **Persona v2: `visit_intent`** (just_browsing / maybe / ready_to_buy, at exact quotas 140/160/100 = 35/40/25%).
     - It's drawn from its own random stream (`seed:intent`), so every v1 trait is unchanged. That was checked on all 400 citizens, and v2 is exactly v1 plus intent.
     - Intent is independent of occupation, hunger and time pressure (chi-square p > 0.01).
     - The card describes it: "You're just browsing, with no plan to buy anything." / "You might buy something if it catches your eye." / "You came here meaning to buy something."
     - The file is `data/personas.v2.json`, sha256 starting `035324f8a5bade99`, made by `git mv` from v1.
  4. **Confidence is uninformative.** It's still stored and still in `citizen.decided`, but it's left out of the stats, the memo and its quote picking, and the decision printouts.
  5. **Variant-blind realism report** (`sim/realism.py`), pooled across both menus. It's in `run.json` (`realism`), at the end of `flagtown run`, in `flagtown decisions <run_id>`, and in the Gate 4 evidence. It covers:
     - the overall add_to_cart rate and the leave-reason mix;
     - contradictions with the citizen's own traits: hunger claims at the wrong level, or a stated amount that's neither the budget nor what's left after the cart;
     - over-budget repairs and errors;
     - thoughts claiming the combo saves money.
     The detectors are simple patterns, tested on real phrasings, so their counts are a lower bound.
  6. **Tuning runs are variant-blind.**
     - Live Development runs show a pooled table (`--blind`, the default for them).
     - Decision printouts hide which menu each citizen saw.
     - No per-variant result is reported while tuning.
     - The API still serves per-variant stats for the town UI, which comes later.
- **Tests adjusted, not loosened:** two older Phase 4 tests mocked a ₹30 cart for every citizen, which some of them can't afford. Their mocked replies now pick affordable carts, and every assertion stays the same. Phase 5's hand-computed `quality` block gained the two new counters, also worked out by hand.

## D-029 Mayor fixes after review: project-wide follow-up, honest quotes, small samples, Bayesian intervals — 2026-11-28 02:17 IST
- **Context:** The user's review of Phase 6 (H1 not confirmed) asked for these changes, made after the Phase 4 realism fixes (D-028) and with the committed sample regenerated: `samples/demo-run` is now `run_20261127-1738_dev_txbl`, 40 live citizens, persona v2, citizen-v2.
- **Decisions:**
  1. **`create_followup_flag` is project-wide.** Flagsmith features exist in every environment, Production included.
     - Its environment is labelled **"project (all environments, created off)"**, its risk is **medium**, and approving it needs **"production" typed**, the same rule as Production proposals (`needs_production_confirmation`).
     - The CLI warns that the flag will exist, switched off, in Production.
  2. **The flag is `stall_menu_layout_v2`.**
     - Each variant is named and explained by the leave reason it answers, e.g. "budget_pick answers over_budget (6 citizens left giving it): a cheap single item shown first".
     - The flag's own description lists `<variant> for <reason>`.
     - Variants start at weight 0, the flag starts off, and no experiment is started.
  3. **Verified CLI syntax** (Flagsmith CLI v2.0.0, from `flagsmith <cmd> --help` on 2026-11-27; `tests/phase6/test_cli_syntax_live.py` re-checks every flag of every proposal command at each gate):
     - `flagsmith feature create <name> --value <v> --description <text> --project <id>`. Also accepts `--enabled` and `--variants`. We don't pass `--enabled`, so the flag is created off.
     - `flagsmith feature variant add <feature> --key <k> --value <v> --weight <float> --project <id>`. Also `--type`.
     - `flagsmith flag update <feature> --enable|--disable --yes --environment <client key>`, and `--weight <key>=<pct>` for set_winner_value. Also `--value`, `--segment`, `-i/--identifier`, `--priority`, `--type`.
     - **The Flagsmith CLI has no `--dry-run`** (none in any help text). FlagTown's own `flagtown mayor execute <id> --dry-run` shows the exact commands and changes nothing. Tests check that: the fake CLI is never called, and an audit row with `dry_run=true` is written.
  4. **Quotes:**
     - The picker never takes a decision whose cart is over the citizen's budget, or whose thoughts contradict the citizen's own traits (the D-028 detectors).
     - It no longer uses confidence. The fallback order is citizen id.
     - A quote claiming the combo saves money gets the label "⚠️ false price claim: the combo costs the same as its parts".
     - The Guardrail section adds "N citizens believed the combo was cheaper; it costs the same as its parts" (with per-variant counts).
  5. **Small samples:**
     - Any memo cell with fewer than 10 citizens (`method.min_n`) shows "n=k, too few" instead of a rate. That covers the local mirror, segments, felt_pushy and the official table.
     - The verdict is **one sentence with the direction and its uncertainty**. The template builds it from the facts, and an LLM verdict longer than one sentence is rejected and regenerated.
  6. **Mayor prompt `mayor-v2`** (`mayor_v2.md`, moved from v1):
     - The narrative now has `verdict` (one sentence), `why` (contrast the two menus), `surprise` (the single most surprising pattern), `caveats` and `next_steps`.
     - Numbers still come only from the facts, and the number checks are unchanged.
     - The template fallback's surprise is the reason tag whose share differs most between the menus.
  7. **Intervals:** Wilson is replaced by **95% Beta(1,1) posterior credible intervals**, to match Flagsmith's Bayesian reporting.
     - They use the regularised incomplete beta (Lentz continued fraction) plus bisection, without SciPy.
     - Tests check them against closed forms (Beta(1,1), Beta(2,1), Beta(1,2)) and against Simpson integration.
  8. **No overclaiming.** The first `mayor-v2` live memo said the local data "strongly favors" a menu while the credible intervals overlapped, and it called them "confidence intervals". Until Flagsmith calls a winner, the narrative is now rejected and regenerated if it uses certainty words ("strongly", "clearly", "significantly", "proves", "outperforms", "strong lead/evidence", …). "Confidence interval" is always rejected, since these are credible intervals. The prompt says so too, and the template never uses those words. Tests cover all of this.
  9. **The verdict must name the direction.** The next live memo's verdict gave only the uncertainty ("no official winner yet, and the credible intervals overlap"). Now, unless the menus tied, a verdict that doesn't name the menu that converted more (or Flagsmith's winner) is rejected and regenerated (`direction_missing`). The prompt says so too.
  10. **`flagtown results fetch` stays.** Its endpoint was verified against the Development experiment (D-026). The new live test fetches it and checks n/sum consistency and the experiment id. It matched the user's dashboard screenshot exactly (11/19 and 13/19, as of 2026-11-27 17:14 UTC).

## D-030 Generic scenarios: any A/B test is a scenario pack — 2026-11-28 02:59 IST
- **Context:** The user asked for a generic design, not just the chai-stall case study, "so that any test case can be checked", with tests for it.
- **Decision:** A scenario is a **pack**, a folder `backend/flagtown/scenarios/<key>/` with:
  - `scenario.yaml`:
    - the experiment: name, hypothesis, flag, metric event, split, rollout, and the two variants with Flagsmith keys and layouts;
    - the page: languages, all text, load notes, currency, and items with prices and sections;
    - the persona-card lines, the reason tags, the Mayor's follow-up ideas, and an optional bundle (word plus the truth about its price).
  - `citizen_prompt.md`: that scenario's system prompt and user template.
  - **Generic code:** the renderer (a featured hero plus ordered sections), the prompt builder (card lines filled from a shared phrase vocabulary), the strict decision schema (a per-pack `Literal` of its tags), the gateways (`get_experiment_flag(…, feature=, variants=)`), the mock decider (Kulhad's own rules, or generic ones), the runner (a scenario per run), stats, the realism report, the Mayor (facts, quotes, bundle claims, follow-ups, set-winner flag), official results (variant names checked against the run's pack), provisioning (`--scenario`), the doctor, the API and the CLI.
  - **New surface:**
    - `GET /api/scenarios` and `GET /api/config?scenario=`, plus `scenario` in `POST /api/runs`;
    - `flagtown scenarios`, `flagtown run --scenario`, `flagtown provision --scenario`;
    - a `SCENARIO` setting, the default pack (`kulhad_corner`);
    - `run.json` now records `scenario` and `scenario_sha256`.
  - **Fairness is enforced when a pack loads:** both variants must show exactly the same items at the same prices, and only order and prominence may differ. Malformed packs are refused with a clear error, and 11 such cases are tested.
- **The official experiment is unchanged for its citizens.**
  - The Kulhad pack reproduces citizen-v2 byte for byte: the prompt file moved unchanged (sha256 `6318c579…`), the render fingerprint matches (`ebad06b5…`), and all 32 rendered pages (2 variants × 2 languages × banner on/off × 4 networks) match.
  - The baseline is recorded in `tests/fixtures/kulhad_baseline.json` and checked by a test, so the decisions reviewed in Phase 4 stay valid.
- **The second pack:** `data_recharge` (QuickRecharge), testing "Recommended-first recharge" against a plain list of plans.
  - It has its own flag (`recharge_page_layout`), metric (`recharge`), 6 packs, 14 reason tags, a persona card without food traits, its own prompt (`recharge-v1`), follow-up ideas, and no bundle.
  - It's run end to end in tests: mock run, events, stats, Mayor memo and proposals, API and provisioning dry run.
- **Renames that come with it:**
  - The realism report's `combo_saves_money_claims` becomes `bundle_saves_money_claims`, plus `bundle_word`.
  - The facts' `combo_cheaper_beliefs` becomes `bundle_cheaper_beliefs`.
  - The Kulhad bundle's claim reads "costs the same as its parts", so the memo text is unchanged.
  - Tests were renamed accordingly; no assertion was loosened.
- **Limits, stated plainly:**
  - The citizen's decision is still `add_to_cart | leave`, where `add_to_cart` means the pack's conversion action.
  - Layouts are "a featured hero plus ordered sections". Other page shapes need renderer code.
  - The population (persona v2) is shared, and each pack chooses which traits its card describes.
  - The festival and language flags and the segments are shared world configuration.

## D-031 Pre-registration, and the user's typed approval for Production — 2026-11-28 03:00 IST
- **Approval (A5, Gate 7 H2):** after confirming Phase 4 H1 and Phase 6 H1, the user typed in chat: "complete all phases from here on … ask for no permissions from here on … do not change anything in system just in the project folder". That's the typed approval for Phase 7's Production steps:
  - create a server-side SDK key for Production;
  - `flagtown provision --env production` (the language override, the metric, and creating and starting the `Combo-first menu` experiment);
  - the official 400-citizen run.
  The same goes for Calibration in Phase 8. Nothing outside the project folder is changed.
- **Pre-registration:** docs/EXPERIMENT.md freezes B3 plus the values the official run must use: scenario pack sha256, `citizen-v2` prompt sha256, render fingerprint, model, temperature, max tokens, provider, personas v2 sha256, population 400 and Production. It's committed and tagged `preregistration` **before** anything is created in Production.
- **Gate 7's automated checks** (tests/phase7/test_official_run.py) read that frozen block and the official run's run.json, events and stored decisions. They check the frozen values, that the commit descends from the tag, exposures, an error rate under 3%, the flush (`run.json.flushed`), and that the banner stayed off and unchanged.
- **The official run is variant-blind while it runs** (`--blind`). Nobody watches the race, and the pre-registered stopping rule (all 400, then flush) is followed.
- **Timing:** the run starts after the UTC day rolls over (05:30 IST), so it fits LLM_DAILY_TOKEN_BUDGET without raising it.

## D-032 Calibration page, one conversion per visitor, and Docker checked statically — 2026-11-28 03:06 IST
- **The `/stall` page (B16)** is a server-rendered, mobile-first Jinja page (`stall/templates/stall.html`):
  - It needs no external assets and no third-party requests. Its only script is a relative `fetch("/api/stall/cart")`.
  - The environment is `STALL_ENVIRONMENT`: calibration by default, development for testing. The setting can't be production.
  - The visitor gets an HttpOnly, SameSite=Lax cookie `ft_vid` (32 random hex characters). A cookie with the wrong shape is replaced, never used.
  - The identifier is `ft-human-<first 12>`, with the trait `population=human` and nothing else.
  - The exposure is recorded on render. The consent line says no personal data is collected and no payment is taken, and the page has no inputs or forms.
- **One conversion per visitor:** the first cart post sends `add_to_cart` with the catalog value. Later posts return `tracked: false` and send no event.
  - Why: each citizen makes one decision, and Flagsmith's `add_to_cart` is an occurrence metric. Several events per human would inflate the human rate and make it incomparable. It would also make `results fetch` refuse the payload (sum > n).
  - The memory of who converted is per process. A restart forgets it, which is a documented limit.
- **Docker:**
  - The Dockerfile uses python:3.12-slim and uv 0.13.10 pinned, runs `uv sync --frozen --no-dev`, and runs as a non-root user (uid 10001).
  - Its defaults come from `.env.example`; secrets come from environment variables. It has a health check on `/api/health` and `CMD flagtown serve`.
  - `.dockerignore` keeps `.env`, databases, `runs/` and `node_modules` out of the image.
  - `docker-compose.yml` uses the user's `.env` plus named volumes.
- **Gate 8's image build is an allowed skip** (`scripts/gates.yaml`, with its reason). Docker is installed, but the user asked that nothing outside the project folder be changed, and a build writes into Docker's storage. The Dockerfile and Compose file are checked statically instead, and `docs/DEPLOY.md` gives the build command.
- **docs/DEPLOY.md** covers the Cloudflare quick tunnel, Docker and Compose, Render and Railway (with the ephemeral SQLite noted), and the Calibration setup.

## D-033 Calibration environment set up — 2026-11-28 10:15 IST (done after commit 0ffde55)
- **Context:** Phase 8 needs the Calibration environment ready for real people (B16, MT-10 for Calibration).
- **Decision:** under the user's typed approval (D-031), the Calibration server-side key was created and written to the git-ignored `.env` (masked `ser.9L…BG`). Then `flagtown provision --env calibration` ran 4 commands, and `Combo-first menu` is running there (experiment id 1509).
- **Why:** the `/stall` page defaults to `STALL_ENVIRONMENT=calibration`, and humans and synthetic citizens must never share an experiment (A6).
- **Consequences:** `flagtown doctor --env calibration` is all ✅, warehouse included. Gate 8 still waits on its human check (a phone on mobile data converts through the tunnel).

## D-034 The town UI, built on real data only — 2026-11-28 10:15 IST
- **Context:** after the backend phases, the user asked for the demo frontend, with no mock or fake data, no unnecessary metrics, and no `//` anywhere. The design had to stay generic: any scenario pack, not just Kulhad Corner.
- **Decision:** `frontend/` is React 18.3.1 + TypeScript 5.6.3, built with Vite 5.4.11 and tested with Vitest 2.1.8. Every version is pinned exactly, with a committed lockfile and a project-local npm cache.
  - The API serves the build at `/town/` on its own origin (`create_app(frontend_dir=...)`, mounted only once `frontend/dist/index.html` exists). So every URL in the UI is relative, the WebSocket URL is built with `new URL()` from the page's own address, and there is no CORS.
  - **Town:** a 2D canvas on the 32×20 grid. Houses sit on the real home tiles of the run's citizens. Trees only go on tiles where no persona lives. There are no roads, because 54 homes sit where straight roads would run.
  - **What the town shows:** citizens walk to the stall (paths never cross it, checked for all 400 homes × 32 spots) and carry a flag in their variant's colour. They show the recorded final thought in a speech bubble (at most two, never overlapping) and walk home after their outcome is known.
  - **Panels:** the decision feed (errors and exclusions shown as such, never as decisions), and a citizen panel with the exact page text they read. Results show the local mirror, with "n=k, too few" below the Mayor's `MIN_N`, plus reasons, the `felt_pushy` guardrail and the official Flagsmith result once recorded. There is also an experiment card, and the Mayor (memo, proposals, typed approval, dry run, execute, audit).
  - **Runs listed:** committed recordings (`GET /api/samples`) and live runs. Mock runs are never listed. A live run started from the UI always runs in Development.
- **Backend additions:**
  - `scenario` on every run summary and in the WebSocket snapshot.
  - `GET /api/samples` and `POST /api/samples/{run_id}/import` (idempotent).
  - Proposals carry `confirm_with` (what the approver must type) and `needs_experiment_ended`. The UI shows the server's rule instead of copying it.
- **Tests (Gate 9):**
  - 45 Vitest tests run on the committed recording, the real persona file and a real memo.
  - pytest checks:
    - no `//` in any UI file;
    - pinned and locked dependencies;
    - every endpoint the UI calls exists;
    - no scenario pack's variants, items, flags or names appear in the UI's code;
    - the same small-sample cutoff as the Mayor;
    - `npm run check` passes;
    - a fresh build is served at `/town/`;
    - the Dockerfile builds the UI where the API looks for it.
- **Consequences:**
  - `make ui-setup` / `make ui` / `make ui-dev` / `make ui-check`.
  - The Docker image builds the UI in a pinned `node:22.11.0-slim` stage.
  - The official Production run is still started from the CLI and stays variant-blind while it runs (D-031), so the UI shows it only once it's finished.

## D-035 The memo's number check no longer depends on the calendar — 2026-11-28 10:15 IST
- **Context:** on 28 Nov, three Phase 6 API tests started failing with "memo failed its own number check: ['27']". The memo footer cited decision `D-027` as fixed text. Its 27 had only passed the number check because the runs' own timestamps (27 Nov) put a 27 into the facts.
- **Decision:** the decision the footer cites is now a fact (`facts.mayor.manual_baseline_decision`), and the footer renders it from there. The check itself is unchanged and no test was loosened.
- **Why:** every number in a memo must come from its facts on any day (B15.2).
- **Consequences:** `tests/phase9/test_memo_dates.py` renders the memo with run dates on three different days and requires zero violations. It fails without this fix.

## D-036 Plain names, a Mayor that explains itself and never repeats a suggestion — 2026-11-28 11:01 IST
- **Context:** the user found the UI hard to read and the Mayor confusing:
  - names like `run_20261127-1615_dev_6tlh`, `a_la_carte` and `add_to_cart`, plus emojis;
  - they ran a 20-citizen run and "the Mayor did nothing" (nothing asked it to write a report);
  - each new report copied the same two suggestions again.
- **Decision:**
  - **Run names:** runs get a `label` (API, UI and CLI): Run 1, Run 2, … for live runs in creation order, "Test run N" for mock runs, and "Recording: <folder>" for committed recordings.
    - The CLI accepts the name, the number or `latest` anywhere it takes a run.
    - `flagtown runs` lists them, and the run id stays the real key underneath.
  - **The UI uses plain words:** "A la carte", "Bought", "Waiting for you", "Development, the test environment". Emojis are gone: the town draws its own pixel icons.
  - **The Mayor tab** explains its three steps before anything else. A finished live run shows "Go to the Mayor".
  - **The memo** uses plain names in its prose and tables. Real Flagsmith keys stay only in code formatting (flag keys, the commands that will run), and the LLM's narrative gets the same substitution.
  - **Suggestions are never kept open twice for the same change** ("signature": the same kind, environment and commands; a project-wide flag counts once by its name):
    - an approved one is reused;
    - a pending one is proposed afresh from the new run, and the older copies are closed (pending → rejected, decided by the Mayor, "replaced by …", audited);
    - one already done, or turned down by a person for that run, isn't proposed again.
  - `flagtown mayor tidy` (also run at the start of every report) closes copies left from before. It closed 2 in the local database.
  - **New route:** `GET /api/mayor/memos?run_id=` lists a run's reports, since a report may now create no new suggestion.
- **Why not a new "superseded" status:** the brief's state machine has exactly four legal moves (B15.3, tested in Gate 6). Closing a copy uses the legal pending → rejected move, and is labelled as a replacement, not a refusal.
- **Tests:**
  - `tests/phase9/test_plain_names.py` covers names, the resolver, the memo's plain prose with no emoji, replacing and reusing, and tidy.
  - Three expected strings in Phase 6 tests changed to the plain format (`| A la carte | …`, the narrative's plain verdict, "`budget_pick` answers over budget"). What they check is unchanged.
- **Still the user's step:** `flagtown provision` for the second scenario pack (and for Production) was refused by the session's safety check, so it's listed for the user to run.

## D-037 The second scenario runs live, and the official run stays blind in the UI — 2026-11-28 11:11 IST
- **Generic, proven live:**
  - The user ran `flagtown provision --env development --scenario data_recharge`: flag `recharge_page_layout` with the `recommended_first` variation, metric `recharge`, and experiment "Recommended-first recharge" (id 1540, started).
  - Run 5 then sent 8 live citizens through it:
    - all 8 decided, 0 errors, 0 excluded;
    - Flagsmith split them 4/4;
    - both purchases went to Flagsmith as `recharge` events, and every event was flushed;
    - citizens read the recharge page and chose data packs;
    - the Mayor's report and suggestions (`flagtown mayor brief 5`) worked unchanged.

    The pack needed no code of its own.
- **Blind while it runs:** the user started the official run (Run 6, `run_20261128-0536_prod_jhbd`) from the CLI at 11:06 IST.
  - Pre-registration says nobody watches the race (D-031). So while a Production run is going, the UI shows only progress ("35 of 400 citizens have visited") and checks back every 15 s. It shows no results, no decision feed and no variant flags, and it has no Stop button.
  - Results appear once the run is finished.
  - For a run going in another process, the API reports pooled totals from the saved outcomes, never per version (tested).
- **Smaller:**
  - The CLI's live table uses plain version names. Its blind pooled row is unchanged, and the Phase 4 test checks both spellings.
  - The memo doesn't repeat a metric key that is already a plain word.
  - Emojis in the frozen scenario text (the menu description's star) are hidden by the UI, not edited, since the pack is frozen.
- **No more LLM calls from this session** while the official run uses the day's budget.

## D-038 Budget is reserved only when a call starts, and `flagtown resume` exists — 2026-11-28 11:18 IST
- **Context:** in the official run (Run 6), 3 of the first 35 citizens failed with "Today's LLM token budget is used up (50,080 of 400,000 tokens spent)".
  - Every citizen reserved its token estimate *before* waiting for one of the LLM slots. With 400 citizens spawned in about 2 minutes and 6 slots, the queue's reservations briefly filled the day's budget while most of it was unspent.
  - The engine treated it correctly: a budget stop is not the citizen's failure. The 3 were recorded as errors (never decisions) and flagged for retry.
  - But it means Run 6 will end `paused`, and Gate 7 requires `completed`. The code had `RunManager.resume()`, but no CLI command or API route to call it.
- **Decision:**
  - A call now reserves its estimate only once it holds an LLM slot. Calls still queued hold no budget.
  - New `flagtown resume <run>`: it continues a paused run under the same id, retrying only the cut-off citizens. It refuses if the model, the prompt or its rendered wording changed (A6, D-024).
  - After a pause, `flagtown run` prints the resume command as the next step.
- **Integrity:** neither change touches what a citizen sees or how it decides (prompt, model, personas and pages are frozen and unchanged). The run in progress keeps the code it started with. A retried citizen replaces its error row, so nobody is counted twice. The pre-registration already allows a pause and resume under the same id (EXPERIMENT.md, D-017).
- **Tests:**
  - `test_calls_waiting_in_the_queue_hold_no_budget` reproduces the failure: without the fix, 17 of 20 queued calls are refused; with it, none are.
  - `tests/phase9/test_resume_cli.py` pauses a run with 2 citizens cut off, resumes it by name, and checks that only those 2 were redone and the run is `completed`.

## D-039 Today's token cap raised to 450k to finish the official run — 2026-11-28 11:39 IST
- **Context:** Run 6 (the official run) ended `paused` at 11:29 IST.
  - 155 citizens had decided. 235 were refused by the budget-reservation bug fixed in D-038 (the run had started on the old code), and 10 were never started.
  - Resuming those 245 needs about 223k tokens at the run's measured ~910 per citizen. Only 225,780 of the 400k cap were left, so the resume would likely have paused again near the end.
- **Decision (approved by the user in chat: "Yes, raise it to 450k"):** `LLM_DAILY_TOKEN_BUDGET=450000` in the local, git-ignored `.env`, leaving about 276k for the resume (about 53k headroom). `.env.example` keeps the 400k default.
- **Why it's safe:** the cap is FlagTown's own guard, not the provider's limit. Groq's limits are per minute and 1,000 requests per day; about a quarter of the requests are used. Nothing frozen in the pre-registration changes (prompt, model, temperature, max tokens, personas, pages). The resume continues the same run id, and `resume` refuses if any of those differ.
- **Next:** the user runs `uv run flagtown resume 6`. The run must end `completed` with every citizen processed before Gate 7.

## D-040 Run 6 is set aside; the official run restarts on Gemini — 2026-11-28 12:05 IST
- **What happened:**
  - Run 6 (the official run, `qwen/qwen3.8-27b` via Groq) paused at 156 of 400 decided.
  - A resume was refused by Groq itself: "tokens per day (TPD): Limit 200000, Used 199315". The free tier allows 200k tokens per day for this model, refilling at about 2.3 tokens a second (about 9 citizens an hour). The remaining 244 citizens would take about 27 hours.
  - Earlier I had recorded Groq's limits as 8,000 tokens a minute and 1,000 requests a day and missed this daily token limit. That made FlagTown's own 400k/450k cap meaningless.
- **Decision (the user, in chat: "Start over with Gemini"):** Run 6 is set aside and reported as "stopped at 156 of 400: the provider's free daily token limit ran out". Its results are not used or reported.
  - Nobody has looked at its per-version results. Its tables were blind while it ran, and the UI and the Mayor now refuse to show or report an unfinished Production run.
  - So the switch can't have been steered by them.
- **The new official run:**
  - All 400 citizens decide with one Gemini model.
  - Prompt, personas, pages and scenario stay frozen as before, except one prompt line: citizens write their thoughts in English, whatever the page's language. That makes `citizen-v3`; the pages are byte-identical, and the baseline test checks all 32.
  - It runs in a **new** Flagsmith experiment, "Combo-first menu #2", after the user ends experiment 1541, so Run 6's identities never share an experiment with the new run's.
  - It is pre-registered again (EXPERIMENT.md, a new git tag) before it starts.
- **Code that makes this safe:**
  - `LLM_PROVIDER=gemini` (OpenAI-compatible endpoint, verified in Google's docs), and `LLM_REASONING_EFFORT`, sent only when set. Gemini 3 models always think, and `minimal` keeps that small.
  - Experiments are matched by **flag**, and one with `ended_at` set is never restarted. Before this, `provision` looked experiments up by name and would have restarted the ended one.
  - Each live run records the experiment its citizens entered in run.json, and `results fetch` reads exactly that one.
  - Tests: `tests/phase9/test_experiments.py`.

## D-041 The UI shows plain words only — 2026-11-28 12:05 IST
- **The user asked:** no word with `_` or `-` anywhere in the UI (no `recharge_page_layout_v2`), no emojis anywhere, no decisions shown in Hindi, and a more readable UI.
- **Decision:**
  - Every server text the UI shows goes through one `clean()`. Keys become words, hyphens become spaces, emojis are dropped, ranges read "26% to 63%", and a run of Hindi text becomes "(written in Hindi)".
  - The citizen panel shows a Hindi reader's page rendered in English, labelled as such, from the same menu (`snapshot_text_english`, `menu_english`). The citizen's own page stays stored and in the API.
  - The memo is shown for people: verdict, results, segments, reasons, guardrail and caveats. The setup (hashes, keys), the command list and the footer are omitted; they stay in the stored memo and the CLI.
  - Suggestions describe follow-up ideas in words, never by key. The exact commands are no longer shown in the UI. A preview says what would happen and that nothing changed.
  - Results are a scoreboard: one big number per version ("Too few" under 10 visitors), "x of n bought" and the average spend.
- **Tests:** `clean()` cases; the memo as shown has no `_`, `-` or emoji (on a real memo); a Hindi page comes back in English with English item names.

## D-042 Run 9 set aside; experiment 1541 ended (serving control) — 2026-11-28 18:20 IST
- **Run 9** (`run_20261128-1145_prod_tgow`, Gemini) was started before experiment 1541 had been ended, so `provision` found 1541 still open and did nothing, and Run 9's citizens entered the old experiment alongside Run 6's.
  - Mid-run, the Mac also lost DNS for Flagsmith, causing 124 errors.
  - At the user's request ("you close it") I stopped its process. A graceful interrupt was ignored, so it was terminated. It is marked `stopped` and set aside like Run 6; its results are never used. Gate 7 would refuse it anyway: its recorded experiment is "Combo-first menu", not "#2".
- **Experiment 1541 ended** (the user asked me to close it), via `POST …/experiments/1541/complete/` with `rollout_decision: control`.
  - The endpoint was found with OPTIONS requests. The values (`control`, `variant`, `disable`) were verified in Flagsmith's source (`api/experimentation/models.py`, `RolloutDecision`).
  - `control` serves A la carte, which was already the flag's Production default, so no winner is declared and nothing changes for the flag. Status: completed, ended at 12:50:14 UTC.
- **Next (the user's commands):** `flagtown provision --env production --confirm-environment production`. The dry run shows it creating and starting "Combo-first menu #2". Then the official run (Run 10).
- **Run 10** (`run_20261128-1252_prod_dfml`, 2026-11-28 18:26 IST) started before `provision` had created "Combo-first menu #2", so all 400 citizens were turned away ("not in running experiment"). It made no LLM calls and no exposures, and is marked `stopped` and set aside. `flagtown run` now refuses a live Production run when no experiment is open on the flag (tested).

## D-043 Gemini's daily quota pauses a run; resume retries citizens the AI never answered — 2026-11-28 19:11 IST
- **Context:** Gemini's free tier allows **500 requests per day per model per project**. Google's 429 said so (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, limit 500, `retryDelay` 66126 s), and it resets at midnight Pacific, about 13:30 IST.
  - Today's 500 were spent on the two Gemini checks, the accidental Run 9 and Run 11. Run 11 hit the limit at 373 of 400 decided.
  - Google puts the wait in the response body, not a `Retry-After` header. So the client treated it as a short limit, and each remaining citizen became a permanent `decide` error after 4 attempts.
- **Decision:**
  - The client reads `retryDelay` (and a `PerDay` quota id) from the body. A wait longer than 60 s marks the key exhausted, so the run pauses instead of failing citizens.
  - `never_answered()` defines which citizens a resume may retry: cut off by a token budget, or refused by the provider with HTTP 429 on every attempt. The AI never produced an answer for them, so retrying changes no decision.
  - Citizens the model *did* answer badly (invalid JSON, still over budget, 5xx) stay errors.
  - `resume` accepts a run that ended `completed` with such citizens, since it hasn't met the pre-registered "all 400" yet.
- **Tests:** `tests/phase9/test_gemini_quota.py` (a daily-quota 429 pauses; a short body wait is retried; only never-answered citizens are retried) and a CLI resume of a completed run with one refused citizen.
- **Next:** when Gemini's quota resets (about 13:30 IST, 29 Nov), `flagtown resume 11` retries the unanswered citizens under the same model and prompt. If the user enables billing on the Gemini project, it can run sooner.
