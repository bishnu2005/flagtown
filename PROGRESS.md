# FlagTown — Progress
Deadline: 2026-11-29 20:00 IST · Last updated: 2026-11-27 17:12 IST

## Phase board
| Phase | Name | Priority | Status (todo/building/gate-failed/passed/cut) | Target | Passed at | Gate report |
|---|---|---|---|---|---|---|
| 0 | Scaffold and gate machinery | MUST | building | Fri 27 Nov 19:30 IST | — | [phase-0](docs/gates/phase-0.md) (PENDING: H1) |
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
| MT-01 | Register for Toggle Wars on wemakedevs.org | todo | Phase 0 |
| MT-02 | Public GitHub repo `flagtown` (MIT), cloned, `origin` confirmed | blocked | `bishnu2005/flagtown` not found on GitHub (checked 2026-11-27 16:45 IST). The local repo is initialised (`main`); waiting for the user's OK to create it, or for the existing URL |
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
### 2026-11-27 17:12 IST — Phase 0 in progress
- Built: uv project (Python 3.12, exact pins, `uv.lock`); B6 layout; typed config with fail-fast errors; structlog logging with secret masking; FastAPI factory with `/api/health` and the B13 error envelope; CLI (`serve`, `version`, `doctor --offline`); Makefile (`setup dev test lint fmt gate doctor run-dev`); `.gitignore`, `.env.example` (B7 verbatim), MIT LICENSE, README skeleton, doc placeholders; `scripts/secret_scan.py` + pre-commit hook; `scripts/gate.py` + `gates.yaml` (all 10 phases).
- Gate: 114/114 automated · live: N.A. · human: H1 ⏳. Verdict PENDING (report: docs/gates/phase-0.md)
- Decisions: D-003 and D-004 updated; D-005 (secret scan matches key shapes), D-006 (config defaults), D-007 (gate rules), D-008 (dev server, logging, early doctor), D-009 (pins)
- Problems / fixes: (1) the MT-02 GitHub repo doesn't exist yet, so the push waits for the user's OK. (2) Port 8000 is held by the OrbStack container `vendor-risk-platform-backend-1`, so `make dev` now refuses to start there with a clear message; the user picks between stopping it and using another port.
- Next: create and push the repo → user confirms H1 → `make gate P=0 CONFIRM=H1` → commit, tag `phase-0-passed`, push.
