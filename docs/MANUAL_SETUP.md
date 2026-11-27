# Manual setup

Everything a human has to do outside the code, in order. Phase 9 tidies this up. For now it's the running log.

## Done by the owner (dashboard and accounts)

| Task | What | Where |
|---|---|---|
| MT-01 | Register for Toggle Wars | https://www.wemakedevs.org/hackathons/flagsmith → Register now |
| MT-02 | Public GitHub repo `bishnu2005/flagtown` | https://github.com/new (empty: no README, .gitignore or license) |
| MT-03 | Flagsmith account, project **FlagTown**, environments **Development**, **Production**, **Calibration** | https://app.flagsmith.com |
| MT-04 | Server-side SDK key per environment → `.env` `FLAGSMITH_ENV_KEY_*` | Environment Settings → server-side keys (start with `ser.`) |
| MT-05 | Admin API key → `FLAGSMITH_ADMIN_API_KEY`, project id → `FLAGSMITH_PROJECT_ID` | Organisation name → Organisation Settings → API Access → Create API Key |
| MT-07 | Flagsmith Managed Warehouse per environment | Environment Settings › Warehouse › Flagsmith › Enable, then "Send your first event" |
| MT-11 | Groq API key → `.env` `LLM_API_KEY` | https://console.groq.com/keys |
| MT-12 | Log the Flagsmith CLI in | `flagsmith login`, then `flagsmith auth status` |

Check progress at any time with `make doctor` (offline) or `uv run flagtown doctor --env development` (live).

## Done by `flagtown provision` (Flagsmith CLI, D-013)

MT-06 (flags), MT-08 (metric), MT-09 (segments + Hindi override) and MT-10 (experiment) are created with:

```bash
uv run flagtown provision --env development --dry-run   # show the exact commands
uv run flagtown provision --env development             # run them
```

_The commands that actually ran get appended below each time it's used._

### Development, 2026-11-27 (provisioned through the CLI)
1. `flagsmith feature create stall_menu_layout --value a_la_carte --enabled …`
2. `flagsmith feature variant add stall_menu_layout --value combo_first --key combo_first --weight 0`
3. `flagsmith feature create stall_festival_banner --value '🪔 Diwali special — free elaichi upgrade' …` (off)
4. `flagsmith feature create stall_menu_language --value en --enabled …`
5. `flagsmith segment create budget_students|slow_network|hindi_readers --rules '…'` (rules in `backend/flagtown/flags/provision.py`)
6. `flagsmith flag update stall_menu_language --segment hindi_readers --value hi --enable --yes`
7. `flagsmith api …/experiment-metrics/ -X POST` → "Add to cart" (occurrence, up)
8. `flagsmith api …/experiments/ -X POST` → "Combo-first menu" (id 1447), then `…/1447/start/`
