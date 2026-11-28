# Manual setup

Everything a person has to do outside the code, in order, with how to check each step. Keys go in
`.env` (git-ignored) and are never pasted anywhere else. `make setup` creates `.env` from
`.env.example`.

## Accounts and keys

| Task | What | Where | Check |
|---|---|---|---|
| MT-01 | Register for Toggle Wars (add teammates if any) | https://www.wemakedevs.org/hackathons/flagsmith → Register now | the confirmation email |
| MT-02 | A public GitHub repo `flagtown` (MIT), cloned, with `origin` set | https://github.com/new (empty: no README, .gitignore or license) | `git remote -v` |
| MT-03 | A Flagsmith account, project **FlagTown**, environments **Development**, **Production**, **Calibration** | https://app.flagsmith.com | `make doctor` |
| MT-04 | A server-side SDK key per environment → `FLAGSMITH_ENV_KEY_DEVELOPMENT`, `_PRODUCTION`, `_CALIBRATION` (they start with `ser.`) | Environment → Settings → Keys → server-side key | `uv run flagtown doctor --env <env>` |
| MT-05 | An Admin API key → `FLAGSMITH_ADMIN_API_KEY`, and the project id → `FLAGSMITH_PROJECT_ID` | Organisation → Organisation Settings → API Access → Create API Key | `make doctor` |
| MT-07 | The Flagsmith Managed Warehouse, in every environment (events are rejected without one) | Environment Settings › Warehouse › Flagsmith › Enable | doctor's `warehouse` row |
| MT-11 | An LLM key → `LLM_API_KEY` (Groq; extra keys `LLM_API_KEY_2`/`_3` for failover) | https://console.groq.com/keys | doctor's `LLM ping` row |
| MT-12 | The Flagsmith CLI, installed and logged in | `brew install Flagsmith/tap/flagsmith`, then `flagsmith login` | `flagsmith auth status` |

## Flagsmith resources (created by `flagtown provision`)

MT-06 (the three flags with labelled variations), MT-08 (the `add_to_cart` metric), MT-09 (the
three segments and the `stall_menu_language` → `hi` override) and MT-10 (the `Combo-first menu`
experiment, 100%, 50/50) are created per environment by one command, through the Flagsmith CLI
(D-013). It creates only what's missing, and `--dry-run` prints the exact commands first.

```bash
uv run flagtown provision --env development --dry-run
```

```bash
uv run flagtown provision --env development
```

```bash
uv run flagtown provision --env calibration
```

```bash
uv run flagtown provision --env production --confirm-environment production
```

Then `uv run flagtown doctor --env <env>` must be all ✅. It only reads from Flagsmith, using
transient identities, and records no exposures.

| Environment | Experiment | Used for |
|---|---|---|
| Development | id 1447 | pipeline tests, tuning runs (variant-blind), the live UI demo |
| Calibration | id 1509 | real humans on `/stall` only (D-033) |
| Production | id 1541 (metric 1610), provisioned by the user 28 Nov 2026 | the official pre-registered 400-citizen run (D-031) |
| Development (QuickRecharge) | id 1540, `recharge_page_layout` | the second scenario pack's live runs (D-037) |

### What `provision` ran in Development (2026-11-27)
1. `flagsmith feature create stall_menu_layout --value a_la_carte --enabled …`
2. `flagsmith feature variant add stall_menu_layout --value combo_first --key combo_first --weight 0`
3. `flagsmith feature create stall_festival_banner --value '🪔 Diwali special — free elaichi upgrade' …` (off)
4. `flagsmith feature create stall_menu_language --value en --enabled …`
5. `flagsmith segment create budget_students|slow_network|hindi_readers --rules '…'` (rules in `backend/flagtown/flags/provision.py`)
6. `flagsmith flag update stall_menu_language --segment hindi_readers --value hi --enable --yes`
7. `flagsmith api …/experiment-metrics/ -X POST` → "Add to cart" (occurrence, higher is better)
8. `flagsmith api …/experiments/ -X POST` → "Combo-first menu" (id 1447), then `…/1447/start/`

## During and after the official run

| Task | What | How |
|---|---|---|
| MT-13 | Screenshots of the Flagsmith panels → `docs/screenshots/` | the experiment's Overview (Exposures) and Results panels, for Development and Production |
| MT-14 | End the Production experiment once the result has settled | Experiments → Combo-first menu → End experiment. Then `uv run flagtown results fetch <run_id>`, and only after that may the Mayor's `set_winner_value` be approved |
| MT-15 | Share the calibration link with 30–50 real people | run `make dev` and `cloudflared tunnel --url http://localhost:8000`, then share `https://<random>.trycloudflare.com/stall` ([DEPLOY.md](DEPLOY.md)) |

## Checking everything at once

```bash
make doctor
```

```bash
uv run flagtown doctor --env development
```
