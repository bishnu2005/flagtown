# FlagTown — Progress
Deadline: 2026-11-29 20:00 IST · Last updated: 2026-11-28 19:14 IST

## Phase board
| Phase | Name | Priority | Status (todo/building/gate-failed/passed/cut) | Target | Passed at | Gate report |
|---|---|---|---|---|---|---|
| 0 | Scaffold and gate machinery | MUST | passed | Fri 27 Nov 19:30 IST | Fri 27 Nov 18:29 IST | [phase-0](docs/gates/phase-0.md) |
| 1 | Flagsmith connection | MUST | passed | Fri 27 Nov 22:00 IST | Fri 27 Nov 20:55 IST | [phase-1](docs/gates/phase-1.md) |
| 2 | Citizens and menu | MUST | passed | Fri 27 Nov 23:59 IST | Fri 27 Nov 21:00 IST | [phase-2](docs/gates/phase-2.md) |
| 3 | Simulation engine (offline) | MUST | passed | Sat 28 Nov 01:00 IST | Fri 27 Nov 21:25 IST | [phase-3](docs/gates/phase-3.md) |
| 4 | Real citizens (LLM) | MUST | passed | Sat 28 Nov 11:30 IST | Sat 28 Nov 02:36 IST | [phase-4](docs/gates/phase-4.md) |
| 5 | API, stats, world flags | MUST | passed | Sat 28 Nov 14:00 IST | Fri 27 Nov 22:53 IST | [phase-5](docs/gates/phase-5.md) |
| 6 | Mayor agent | MUST | passed | Sat 28 Nov 17:00 IST | Sat 28 Nov 02:39 IST | [phase-6](docs/gates/phase-6.md) |
| 7 | Official Production run | MUST | building | Sat 28 Nov 18:30 IST | — | — |
| 8 | Calibration page + deploy docs | SHOULD | building | Sat 28 Nov 21:00 IST | — | — |
| 9 | Results and docs | MUST | building | Sun 29 Nov 12:00 IST | — | — |

## Manual tasks
| ID | Task | Status | Notes |
|---|---|---|---|
| MT-01 | Register for Toggle Wars on wemakedevs.org | todo | Steps given 17:16 IST (https://www.wemakedevs.org/hackathons/flagsmith); waiting for `done MT-01`. Not a Gate 0 check, but needed before submission |
| MT-02 | Public GitHub repo `flagtown` (MIT), cloned, `origin` confirmed | done | Created by the user; verified public + empty, `origin` = https://github.com/bishnu2005/flagtown.git, first commit pushed 17:26 IST; its message was rewritten without the AI co-author line and force-pushed at the user's request (now 1878c50, D-011) |
| MT-03 | Flagsmith sign-up → organisation → project FlagTown; envs Development, Production, Calibration | done | project 56798 in organisation Maksad; Development, Production, Calibration |
| MT-04 | Server-side SDK key per environment → `.env` | done | Development, Production (`ser.Ct…bU`) and Calibration (`ser.9L…BG`) |
| MT-05 | Admin API key → `FLAGSMITH_ADMIN_API_KEY`; note project ID | done | admin key + FLAGSMITH_PROJECT_ID=56798 |
| MT-06 | Create the 3 flags from B8 with labelled variations | done (Development) | `flagtown provision` (D-013) |
| MT-07 | Enable Flagsmith Managed Warehouse per environment | done | doctor shows the warehouse in Development, Production and Calibration |
| MT-08 | Create metric `add_to_cart` (occurrence, higher is better) | done (Development) | `flagtown provision` |
| MT-09 | Create 3 segments + `stall_menu_language` override (`hi`) | done (Development) | `flagtown provision` |
| MT-10 | Create + launch experiment `Combo-first menu` | done | Development (id 1447), Calibration (id 1509, D-033), Production (id 1541, metric 1610, provisioned by the user on 28 Nov; Run 6 confirms Hindi readers get the Hindi menu: 119/119) |
| MT-11 | LLM API key (Groq or OpenRouter) → `.env` | done | Groq; model qwen/qwen3.8-27b (D-019). Failover keys `LLM_API_KEY_2`/`_3` are supported (D-017); only one key is set so far |
| MT-12 | Install + authenticate the Flagsmith CLI | done | CLI v2.0.0, authenticated with the admin key |
| MT-13 | Screenshots of Flagsmith panels → `docs/screenshots/` | in progress | phase1-dev-exposures.webp, phase4-dev-experiment-overview.webp, phase4-dev-experiment-results.webp |
| MT-14 | End the Production experiment once the result settles | todo | Phase 9 |
| MT-15 | Share the calibration tunnel link with 30–50 people | todo | Phase 8 |

## Log
### 2026-11-28 19:14 IST — Official Run 11 waits for Gemini's daily quota (resume tomorrow, free)
- Run 11 (`run_20261128-1310_prod_upqy`, experiment "Combo-first menu #2", id 1677) is clean so far: 373 of 400 decided.
- The rest were refused by Gemini's free daily quota (500 requests per model). They are retryable (D-043). No billing, by the user's choice.
- **Exact next steps (anyone can do them):**
  1. After about 13:30 IST on 29 Nov (Gemini's reset at midnight Pacific), run `uv run flagtown resume 11`. It should end `status completed` with 400 decided.
  2. Write `docs/gates/phase-7-run.json` as `{"run_id": "run_20261128-1310_prod_upqy"}`, then run `make gate P=7 CONFIRM=H1,H2`. H1: a screenshot of experiment #2's exposures. H2: the Production approval quoted in D-031.
  3. Run `uv run flagtown results fetch 11`, then `uv run flagtown mayor brief 11`.
  4. Write `docs/RESULTS.md`: the official result with its source (`flagsmith_api`), the run id, the local mirror, segments, reasons, the guardrail, and the runs set aside (6, 9, 10). Then `make gate P=9 CONFIRM=H1`.
  5. Commit, push, record the video (docs/DEMO_SCRIPT.md, docs/RUNBOOK.md), and submit by 29 Nov 20:00 IST.
### 2026-11-28 12:05 IST — Official run restarts on Gemini (D-040); plain-word UI (D-041)
- Run 6 (Groq) is set aside at 156/400: Groq's free tier caps this model at 200k tokens a day. Its results stay unseen and unreported.
- Built:
  - Gemini provider.
  - An ended experiment is never restarted; each run records its experiment.
  - citizen-v3 (thoughts in English).
  - The UI has no `_`, `-` or emojis, a scoreboard, and English pages.
  - Unfinished Production runs stay hidden, with no replay or report.
- Waiting on the user: MT-16 (Gemini key in `.env`).
- Then:
  - a small Development check;
  - pre-register again;
  - the user ends experiment 1541 and provisions "Combo-first menu #2";
  - the official Gemini run.
### 2026-11-28 11:39 IST — Official run paused; resuming
- Run 6 paused: 155 decided, 235 refused by the budget-reservation bug (fixed in D-038 after the run started), 10 not started.
- The token cap was raised to 450k for today, with the user's approval (D-039).
- Next: `uv run flagtown resume 6` to finish all 400, then Gate 7.
### 2026-11-28 11:11 IST — The official run is going; the second scenario ran live
- Built:
  - The UI shows the official run blind (progress only).
  - The API reports pooled progress for runs in another process.
  - Plain names in the CLI table (D-037).
- Done by the user:
  - Production provisioned (metric, Hindi override, experiment started).
  - The official run started at 11:06 IST: Run 6, `run_20261128-0536_prod_jhbd`.
  - QuickRecharge provisioned in Development (experiment 1540).
- Live: Run 5 (QuickRecharge, 8 citizens) completed with 0 errors and every event flushed.
- Next: when Run 6 completes, Gate 7, then the official result, the Mayor's report, RESULTS.md and Gate 9.
### 2026-11-28 11:01 IST — Plain names and a clearer Mayor (D-036)
- Built:
  - Runs named Run 1, Run 2… in the UI, API and CLI (`flagtown runs`, `mayor brief 4`, `latest`).
  - Plain words and no emojis in the UI and the memo.
  - A Mayor tab that explains itself.
  - Suggestions never duplicated (reuse approved ones, replace pending copies, `mayor tidy`).
  - `GET /api/mayor/memos`.
- Gate: offline all pass except Gate 9's RESULTS check (waits for the official run) · UI tests 50.
- Next:
  - The user runs `flagtown provision --env production --confirm-environment production` and the official run.
  - Optionally `flagtown provision --env development --scenario data_recharge` for a live run of the second scenario.
### 2026-11-28 10:19 IST — Phase 9 docs written
- Built:
  - README with every required section and a real town screenshot.
  - ARCHITECTURE (Mermaid components + one citizen's visit), MANUAL_SETUP (MT-01–MT-15), AI_TOOLS, DEMO_SCRIPT (3:00) and `prompts/`.
- Gate 9 (offline): 30/31. The remaining check needs RESULTS.md, which waits for the official Production run.
- Also: a live 20-citizen Development run started from the town UI completed with 20/20 decisions and 0 errors (`run_20261128-0445_dev_xgsm`).
- Next:
  - The user provisions Production and runs the official 400 (MT-10).
  - Then Gate 7, `results fetch`, the Mayor brief and RESULTS.md, then Gate 9.
### 2026-11-28 10:15 IST — Phases 7–9 in progress
- Built:
  - Pre-registration frozen and tagged `preregistration` (D-031).
  - Calibration environment set up (D-033).
  - The `/stall` calibration page and Docker (D-032).
  - The town UI on real data only, plus the samples API and proposal approval hints (D-034).
  - The memo number-check calendar fix (D-035).
- Gate: offline 544 passed + 1 allowed skip (Docker build, D-032) · UI: 45 Vitest tests, type check and build pass.
- Decisions: D-031–D-035.
- Problems / fixes:
  - Automated provisioning of Production was refused by the session's safety check, so the user runs it.
  - The memo footer's `D-027` only passed the number check on 27 Nov (D-035).
- Next:
  - The user provisions Production and starts the official 400-citizen run (CLI, `--blind`).
  - Meanwhile: Phase 9 docs.
  - Phase 8 waits on H1 (the phone test).
### 2026-11-28 02:39 IST — Phase 6 passed
- Built: the Mayor (checked memos with mayor-v2, gated proposals, audited executor, results record and fetch). Details in D-026, D-027, D-029.
- Gate: 480/480 automated · live: 4/4 (Mayor toggle read back by the SDK, Admin API fallback, results fetch, CLI syntax) · human: H1 ✓ (the regenerated memo)
- Decisions: D-026, D-027, D-029
- Problems / fixes: none new.
- Next: generic scenarios, then pre-registration and Phase 7, approved in chat.

### 2026-11-28 02:36 IST — Phase 4 passed
- Built: real LLM citizens (citizen-v2, persona v2, budget repair, realism report). Details in the 02:26 entry and D-022 to D-024 and D-028.
- Gate: 358/358 automated · live: pass (20 citizens in Development) · human: H1 ✓ (the 10 decisions of the 40-citizen tuning run), H2 ✓ (conversions in the Development experiment, screenshots in docs/screenshots/)
- Decisions: D-022, D-023, D-024, D-028
- Problems / fixes: none new.
- Next: Phase 6 gate with H1, then generic scenarios and Phase 7 (the user approved all remaining phases in chat).

### 2026-11-28 02:26 IST — Phases 4 and 6 in progress (realism and Mayor fixes from review)
- Built:
  - **Phase 4 realism (D-028):** persona v2 adds `visit_intent` (140/160/100, own random stream, so v1 traits are unchanged). The persona card is plain language and the prompt is now citizen-v2. A cart over budget gets one neutral repair, and if it's still over it becomes an `over_budget` error (counted per variant, stored per decision; older DBs migrated). Confidence is left out of stats and the memo. A variant-blind realism report is in run.json, `flagtown run` (pooled table for live Development runs) and `flagtown decisions`.
  - **Phase 6 fixes (D-029):** the follow-up flag is `stall_menu_layout_v2` (project-wide, medium risk, "production" typed, each variant tied to a leave reason). Quotes exclude over-budget and self-contradicting decisions and label false price claims, with a "believed the combo was cheaper" count. Cells with n < 10 read "too few". The verdict is one sentence with direction and uncertainty. The prompt is mayor-v2 (contrast and surprise) with overclaim and direction guards. Intervals are Beta(1,1) credible intervals. `results fetch` has a live test. CLI syntax is verified with `--help`.
  - **Sample regenerated:** samples/demo-run is the 40-citizen live tuning run `run_20261127-1738_dev_txbl`.
- Gate: gates 0–3 rerun and passed (earlier human confirmations carried over: repo pushed, Phase 1 exposures, websocat) · gate 5 rerun: PASS (399/399, live banner flip) · gate 4: 358/358 + live 20-citizen run ✅, H2 ✓ (your dashboard screenshots), H1 ⏳ · gate 6: 480/480 + live 4/4 ✅, H1 ⏳
- Decisions: D-028, D-029
- Problems / fixes:
  - Two older Phase 4 tests mocked carts some citizens can't afford; their replies are now affordable (assertions unchanged).
  - The first mayor-v2 memos overclaimed ("strongly favors") or gave no direction, so guards now reject both.
  - zsh doesn't word-split loop variables, so the gate loop was rerun as explicit commands.
- Tuning runs are variant-blind: no per-menu results are reported until pre-registration.
- Next: you read the 10 decisions (Phase 4 H1) and the regenerated memo (Phase 6 H1). Then pre-registration and Phase 7, which needs typed Production approval.

### 2026-11-27 22:53 IST — Phase 5 passed
- Built: the full B13 REST contract, stats with the over-budget count, the world poller (only during runs) with `world.flags_changed` on the stream and in run.json, `GET /api/world`, `flagtown world show|watch`, `export-sample` + `samples/demo-run/`, generated `docs/API.md` (details in the 22:14 entry).
- Gate: 364/364 automated · live: pass (a CLI banner flip in Development reached the run stream within 10 s of the toggle, then was reverted) · human: H1 ✓ (the user ran `flagtown world watch --env development` and toggled the banner in the dashboard: on at 22:50:57 IST, off at 22:51:22 IST, both `world.flags_changed` events printed)
- Decisions: D-025
- Problems / fixes: none new since the 22:14 entry.
- Next: the remaining human checks (Phase 4 H1/H2, Phase 6 H1), then Phase 7, which needs typed Production approval.

### 2026-11-27 22:41 IST — Phase 6 in progress
- Built: Mayor facts (local mirror + Wilson intervals + exact Beta posterior, quotes by fixed rules, verdict in code), memo (code template + LLM narrative `mayor_v1.md`, strict number check, 2 regenerations then template), proposals (toggle_flag, create_followup_flag, set_winner_value; exact argv commands), approval state machine (typed environment for Production, experiment_ended for set_winner_value), executor (CLI first, verified Admin API fallback for toggles, dry-run, an audit row per attempt + a closing executed/failed row), `flagtown mayor brief|memo|list|approve|reject|execute`, `flagtown results record|fetch`, `flagtown import-sample`, Mayor + audit API (plus `POST …/execute`).
- Gate: 421/421 automated · live: pass (Mayor toggle via CLI read back by the SDK in 5.5 s, audit `executed`; Admin API fallback read back in 5.4 s; banner reverted) · human: H1 ⏳ (docs/gates/phase-6-memo.md). Batched now (D-021).
- Decisions: D-026 (Mayor design, verified versioning API, results payload, set_winner via weights after MT-14), D-027 (≈ 45 min manual baseline, an estimate)
- Problems / fixes: memo tokens weren't counted in the daily budget after a restart, so they now are (D-017). Random ids could have lent digits to the number check, so the narrative is now checked against numeric facts only. The first live memo misattributed a leave reason and mentioned pooled counts with no official result, so the Mayor prompt now keeps each menu's reasons separate (the citizen prompt is untouched).
- Next: the user confirms the batched human checks (Phase 4 H1/H2, Phase 5 H1, Phase 6 H1) → gates rerun with CONFIRM → tags. Then Phase 7 (needs typed Production approval).

### 2026-11-27 22:14 IST — Phase 5 in progress
- Built: the full B13 REST contract (config, citizens + detail, run stats with the Flagsmith result, decisions + detail with snapshot and menu, flagsmith-result, world, stall menu + cart), stats with the over-budget count, world poller (only during runs; `world.flags_changed` on the stream and in run.json), `GET /api/world` with a one-interval cache, `flagtown world show|watch`, `flagtown export-sample`, `samples/demo-run/` (the Phase 4 live run), replay from samples on a fresh clone, generated `docs/API.md` (`make api-docs`).
- Gate: 364/364 automated · live: pass (real Development banner flip through the CLI: event 6.5 s after the toggle, revert 1.6 s; flag reverted) · human: H1 ⏳ (toggle in the dashboard while `uv run flagtown world watch` runs). Batched until after Phase 6 (D-021).
- Decisions: D-025 (poll only during runs, storefront A6 rules, API shapes, generated docs, sample, httpx2 dev dep)
- Problems / fixes: FastAPI 0.165 wraps included routers, so a route walker finds them. The first live attempt counted the CLI's own 3–5 s inside the 10 s window, so the window now starts when the toggle is saved, as the spec says (threshold unchanged, CLI time printed separately).
- Next: Phase 6 — Mayor agent, starting right away (D-021).

### 2026-11-27 21:52 IST — Phase 4 in progress
- Built: LLM client (OpenAI-compatible over httpx; retries with backoff + Retry-After; semaphore + requests/tokens-per-minute window; key failover; dev-only fallback provider; daily token budget that refuses or pauses a run), `citizen_v1` prompt (versioned + sha256) and persona card, `LLMDecider` (strict schema, repair ×2, unknown items dropped, server-side cart value, per-decision metadata), run pause/resume on budget, render fingerprint, `scripts/sync_env.py`.
- Gate: 324/324 automated · live: pass (20 citizens in Development: 0 errors, both variants, 15 conversions = 15 `track_event` calls, flushed) · human: H1 ⏳ (docs/gates/phase-4-decisions.md) · H2 ⏳ (conversions in the Development experiment). Batched until after Phase 6 (D-021).
- Decisions: D-022 (httpx instead of the openai SDK), D-023 (prompt layout, "phone" → "device"), D-024 (budget as a hard limit, render fingerprint, over-budget carts measured)
- Problems / fixes: openai 3.60 sends requests through `httpx2`, which respx can't mock, so the client now calls the endpoint with httpx. A smoke citizen overspent its budget: the card now states the limit, and overspends are counted, never corrected (1 of 15 carts in the live run).
- Next: Phase 5 — API, stats, world flags, starting right away (D-021).

### 2026-11-27 21:25 IST — Phase 3 passed
- Built: EventBus (seq, JSONL recording, bounded fan-out), mock citizen (Development-only, IntegrityError elsewhere), engine (one visit = spawned → assigned → thinking → decided → left), stats (local mirror), RunManager (spawn interval, stats every 2 s, graceful stop, flush before complete), SQLite store (7 tables), runs API, WS stream (snapshot + live, replay, 4404), replay (timing ÷ speed), CLI `run`/`replay`, `make run-dev`, scripts/watch_mock_run.sh.
- Gate: 247/247 automated · live: N.A. · human: H1 ✓ (120-citizen mock run watched in websocat)
- Decisions: D-021 (Phases 4–6 run back to back; human checks batched)
- Problems / fixes: the replay-timing fixture was too short to measure, so the run was lengthened (assertion unchanged); `uvicorn.error` log labels were confusing, so they were renamed to `uvicorn` and watcher noise was silenced.
- Next: Phase 4 — Real citizens (LLM), starting right away (D-021).

### 2026-11-27 21:00 IST — Phase 2 passed
- Built: persona generator + data/personas.v1.json (400 citizens), name lists, schema, segment mirror, catalog, renderer (menu JSON + snapshot, en/hi, banner, load note), Scenario interface (D-018), `flagtown personas generate|show`.
- Gate: 220/220 automated · live: pass (9 identities match Flagsmith) · human: none
- Decisions: D-020
- Problems / fixes: the chi-square test helper failed on a zero statistic; fixed the helper, no assertion changed.
- Next: Phase 3 — Simulation engine (offline) (type "proceed").

### 2026-11-27 20:55 IST — Phase 1 passed
- Built: gateway Protocol, SdkGateway, FakeGateway, registry (flush+close on shutdown); Admin API client; CLI runner; `doctor --env` live checks; `flagtown provision` (Development created through the Flagsmith CLI); LLM ping.
- Gate: 146/146 automated · live: pass (smoke + doctor all ✅) · human: H1 ✓ (7 users enrolled, screenshot saved)
- Decisions: D-012 … D-019
- Problems / fixes: the CLI needed `--yes` for flag updates; the SDK dropped events in bursts with buffer 1, so each event is now delivered before the next (D-016); the user had a second empty organisation open in the dashboard.
- Next: Phase 2 — Citizens and menu (type "proceed").

### 2026-11-27 19:03 IST — Phase 1 in progress
- Built: `FlagsmithGateway` Protocol + `SdkGateway` (SDK 6.7.0, remote eval, events on, `to_thread`) + `FakeGateway` (sha256 50/50, exposure dedupe, conversion-after-exposure) + `GatewayRegistry` (flush+close on shutdown); Admin API client; Flagsmith CLI runner; `doctor --env` live checks; `flagtown provision` (CLI-driven setup, D-013); LLM ping.
- Gate: not run yet: 31 offline Phase 1 tests pass locally (145 with Phase 0); live checks wait on the manual tasks.
- Decisions: D-012 (Experimentation facts: variation key = label, `control` reserved, API actions), D-013 (provision through the CLI), D-014 (doctor checks), D-015 (gateway design, Groq)
- Problems / fixes: B3's "control label a_la_carte" conflicts with Flagsmith reserving `control` for the flag's own value. The docs win; variants are named by flag value (D-012).
- Next: user does MT-03/04/05/07/11/12 → `flagtown provision --env development` (project-wide flags/segments approved 19:05 IST, D-013) → `make gate P=1` → H1 Exposures screenshot.

### 2026-11-27 18:29 IST — Phase 0 passed
- Built: everything in the 17:12 entry below. Also: the GitHub repo is live (`origin`, `main` pushed), and commits carry no AI co-author line (the first one was rewritten to `1878c50` with the user's OK).
- Gate: 114/114 automated · live: N.A. (none in Phase 0) · human: H1 ✓ (report: docs/gates/phase-0.md)
- Decisions: D-001 to D-011 (new: D-010 port 8000, D-011 no AI trailer + annotated gate tags)
- Problems / fixes: the user interrupted the first H1 gate rerun to ask for no AI attribution in commits; the commit message was fixed and the gate rerun, which passed.
- Next: Phase 1 — Flagsmith connection, after the user types `proceed`. MT-01 is still open.

### 2026-11-27 17:12 IST — Phase 0 in progress
- Built: uv project (Python 3.12, exact pins, `uv.lock`); B6 layout; typed config with fail-fast errors; structlog logging with secret masking; FastAPI factory with `/api/health` and the B13 error envelope; CLI (`serve`, `version`, `doctor --offline`); Makefile (`setup dev test lint fmt gate doctor run-dev`); `.gitignore`, `.env.example` (B7 verbatim), MIT LICENSE, README skeleton, doc placeholders; `scripts/secret_scan.py` + pre-commit hook; `scripts/gate.py` + `gates.yaml` (all 10 phases).
- Gate: 114/114 automated · live: N.A. · human: H1 ⏳. Verdict PENDING (report: docs/gates/phase-0.md)
- Decisions: D-003 and D-004 updated; D-005 (secret scan matches key shapes), D-006 (config defaults), D-007 (gate rules), D-008 (dev server, logging, early doctor), D-009 (pins)
- Problems / fixes: (1) The MT-02 repo didn't exist; the user is creating it. (2) Port 8000 was held by the OrbStack container `vendor-risk-platform-backend-1`; stopped at the user's request (D-010), and `make dev` now serves on :8000 and shuts down cleanly.
- Next: create and push the repo → user confirms H1 → `make gate P=0 CONFIRM=H1` → commit, tag `phase-0-passed`, push.
