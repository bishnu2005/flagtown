# FlagTown — Progress
Deadline: 2026-11-29 20:00 IST · Last updated: 2026-11-27 18:29 IST

## Phase board
| Phase | Name | Priority | Status (todo/building/gate-failed/passed/cut) | Target | Passed at | Gate report |
|---|---|---|---|---|---|---|
| 0 | Scaffold and gate machinery | MUST | passed | Fri 27 Nov 19:30 IST | Fri 27 Nov 18:29 IST | [phase-0](docs/gates/phase-0.md) |
| 1 | Flagsmith connection | MUST | todo | Fri 27 Nov 22:00 IST | — | — |
| 2 | Citizens and menu | MUST | todo | Fri 27 Nov 23:59 IST | — | — |
| 3 | Simulation engine (offline) | MUST | todo | Sat 28 Nov 01:00 IST | — | — |
| 4 | Real citizens (LLM) | MUST | todo | Sat 28 Nov 11:30 IST | — | — |
| 5 | API, stats, world flags | MUST | todo | Sat 28 Nov 14:00 IST | — | — |
| 6 | Mayor agent | MUST | todo | Sat 28 Nov 17:00 IST | — | — |
| 7 | Official Production run | MUST | todo | Sat 28 Nov 18:30 IST | — | — |
| 8 | Calibration page + deploy docs | SHOULD | todo | Sat 28 Nov 21:00 IST | — | — |
| 9 | Results and docs | MUST | todo | Sun 29 Nov 12:00 IST | — | — |

## Manual tasks
| ID | Task | Status | Notes |
|---|---|---|---|
| MT-01 | Register for Toggle Wars on wemakedevs.org | todo | Steps given 17:16 IST (https://www.wemakedevs.org/hackathons/flagsmith); waiting for `done MT-01`. Not a Gate 0 check, but needed before submission |
| MT-02 | Public GitHub repo `flagtown` (MIT), cloned, `origin` confirmed | done | Created by the user; verified public + empty, `origin` = https://github.com/bishnu2005/flagtown.git, first commit pushed 17:26 IST; its message was rewritten without the AI co-author line and force-pushed at the user's request (now 1878c50, D-011) |
| MT-03 | Flagsmith sign-up → organisation → project FlagTown; envs Development, Production, Calibration | todo | Phase 1 |
| MT-04 | Server-side SDK key per environment → `.env` | todo | Phase 1 (Development first). Check: `make doctor` |
| MT-05 | Admin API key → `FLAGSMITH_ADMIN_API_KEY`; note project ID | todo | Phase 1. Check: `make doctor` |
| MT-06 | Create the 3 flags from B8 with labelled variations | todo | Phase 1 |
| MT-07 | Enable Flagsmith Managed Warehouse per environment | todo | Phase 1 (Development first) |
| MT-08 | Create metric `add_to_cart` (occurrence, higher is better) | todo | Phase 1 |
| MT-09 | Create 3 segments + `stall_menu_language` override (`hi`) | todo | Phase 1 |
| MT-10 | Create + launch experiment `Combo-first menu` | todo | Development: Phase 1 · Production: Phase 7 · Calibration: Phase 8 |
| MT-11 | LLM API key (Groq or OpenRouter) → `.env` | todo | Phase 1. Check: `make doctor` |
| MT-12 | Install + authenticate the Flagsmith CLI | in progress | Installed 2026-11-27 (v2.0.0, D-002/D-004). Auth (`flagsmith login`) happens in Phase 1 |
| MT-13 | Screenshots of Flagsmith panels → `docs/screenshots/` | todo | When asked (Phases 1, 7, 9) |
| MT-14 | End the Production experiment once the result settles | todo | Phase 9 |
| MT-15 | Share the calibration tunnel link with 30–50 people | todo | Phase 8 |

## Log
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
