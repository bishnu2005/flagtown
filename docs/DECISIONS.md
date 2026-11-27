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
