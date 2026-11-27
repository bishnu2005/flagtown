# Phase 6 · one generated memo, for the human check (H1)

Run `run_20261127-1615_dev_6tlh` (the committed live sample) · narrative source **llm** (model `qwen/qwen3.8-27b`, attempts 1).

Cross-check against the stats endpoint (`GET /api/runs/{run_id}/stats`):

| Variant | Exposures | Conversions | Rate |
|---|---|---|---|
| a_la_carte | 11 | 7 | 0.6364 |
| combo_first | 9 | 8 | 0.8889 |

---

# Mayor's memo · Combo-first menu · `run_20261127-1615_dev_6tlh`

## Verdict

There is no official winner from Flagsmith yet. This run's local mirror is directional only.

## Hypothesis

> If Kulhad Corner's menu leads with a featured, one-tap "Chai + Samosa ₹30" combo instead of listing items à la carte, more visitors will add something to their cart, because one bundled decision takes less effort than combining items — especially for budget-conscious and time-pressed visitors.

## Setup

- Environment **development** · mode live · 20 citizens · status completed
- Flag `stall_menu_layout`: a_la_carte (control) vs combo_first · metric `add_to_cart` (occurrence, higher is better) · split 50/50
- Citizens: model `qwen/qwen3.8-27b`, prompt `citizen-v1` (sha256 `a05394e17e49…`), personas sha256 `c8a45c9e4a56…`
- Ran 2026-11-27T16:15:52.235066Z → 2026-11-27T16:17:55.936461Z (UTC)

## Results

### Flagsmith (official)

Not recorded yet. Fetch it with `flagtown results fetch run_20261127-1615_dev_6tlh`, or type in the dashboard numbers with `flagtown results record run_20261127-1615_dev_6tlh`.

### Local mirror (this run only)

| Variant | Exposures | Conversions | Rate | 95% interval (Wilson) | Avg cart ₹ | Errors |
|---|---|---|---|---|---|---|
| a_la_carte | 11 | 7 | 63.6% | 35.4%–84.8% | 27.14 | 0 |
| combo_first | 9 | 8 | 88.9% | 56.5%–98% | 31.88 | 0 |

combo_first − a_la_carte: +25.3 points · P(combo_first converts better) 88.1% (local mirror, Beta(1,1) prior). Totals: 20 citizens, 0 excluded, 0 errors (errors never become decisions).

## By segment

| Segment | a_la_carte | combo_first |
|---|---|---|
| budget_students | 3/4 (75%) | 0/1 (0%) |
| slow_network | 1/2 (50%) | 3/4 (75%) |
| hindi_readers | 2/2 (100%) | 0/0 (—) |

## Why

Citizens who saw the a la carte menu added items because they fit their budget, found good value, liked a specific item, or made an easy choice. Those who left the a la carte menu cited being over budget, wanting coffee, not being hungry, having no time, or a slow page. Citizens who saw the combo first menu added items because it fit their budget, was an easy choice, they wanted coffee, or found good value. Those who left the combo first menu cited being over budget or a slow page.

- Top reasons, a_la_carte: fits_budget (8), good_value (3), liked_item (3), easy_choice (3), over_budget (3)
- Top reasons, combo_first: fits_budget (8), easy_choice (6), wants_coffee (4), good_value (4), over_budget (1)

> “I love that combo, it saves money and gives me my favorite snack.” — Salman Mahapatra (c0002, saw a_la_carte, add_to_cart; good_value, fits_budget, liked_item)
>
> “Coffee is twenty rupees, over budget. Too hungry to eat just samosa.” — Bhavana Marak (c0006, saw a_la_carte, leave; over_budget, wants_coffee, no_time)
>
> “I can afford exactly this combo and it satisfies my hunger immediately.” — Pema Das (c0005, saw a_la_carte, add_to_cart; fits_budget, easy_choice, liked_item)
>
> “Coffee and a vada pav. Fills me up, fits budget, and I prefer coffee.” — Rutuja Parikh (c0001, saw combo_first, add_to_cart; wants_coffee, fits_budget, easy_choice)
>
> “I can't afford even the cheapest chai, so I'm leaving to find something else.” — Uma Wadia (c0009, saw combo_first, leave; over_budget, slow_page)
>
> “Coffee beats chai, and vada pav fills me up for ₹40.” — Aftab Wadia (c0004, saw combo_first, add_to_cart; wants_coffee, fits_budget, easy_choice)

## Guardrail

- `felt_pushy` among decided citizens: a_la_carte 0% · combo_first 0%
- Carts over the citizen's own budget (counted, never corrected): a_la_carte 1 · combo_first 0

## Caveats

Synthetic citizens are directional, not proof. No official counts are available from Flagsmith for this run.

## Proposed actions

The proposal to create the follow-up flag stall_followup_over_budget waits for a human to approve it. The proposal to turn the festival banner on in Development waits for a human to approve it.

- **Create the follow-up flag stall_followup_over_budget (off, no experiment)** (`prop_20261127-1708_nyya`, create_followup_flag, development, risk low, reversible)
  The most common reasons citizens left were over_budget (4), wants_coffee (2), not_hungry (2). Each one becomes a variant to test next: budget_pick: a cheap single item (cutting chai or a samosa) shown first; coffee_combo: a filter coffee and samosa combo at its parts' price; drinks_first: drinks listed before snacks. Every variant starts at weight 0 and the flag starts off, so nobody sees any of them until someone sets up a new experiment.
  - `flagsmith feature create stall_followup_over_budget --value current_menu --description 'Follow-up to Combo-first menu: ideas from the top leave reasons (over_budget, wants_coffee, not_hungry). Off by default; no experiment is started.' --project 56798`
  - `flagsmith feature variant add stall_followup_over_budget --key budget_pick --value budget_pick --weight 0 --project 56798`
  - `flagsmith feature variant add stall_followup_over_budget --key coffee_combo --value coffee_combo --weight 0 --project 56798`
  - `flagsmith feature variant add stall_followup_over_budget --key drinks_first --value drinks_first --weight 0 --project 56798`
- **Turn the festival banner on in Development** (`prop_20261127-1708_u6oj`, toggle_flag, development, risk low, reversible)
  The festival banner was off for this whole run, so no citizen could react to it. Turning it on for the next Development run tests whether it draws visitors in (the curious_banner reason) without touching either menu.
  - `flagsmith flag update stall_festival_banner --enable --yes --environment QiFB6LcQiRk6iZPvzjLaBB`

Approve with `flagtown mayor approve <id> --by <your name>` (it asks you to type the environment name) or `POST /api/mayor/proposals/<id>/approve`, then run it with `flagtown mayor execute <id>` (add `--dry-run` to preview).

---
*Memo `memo_20261127-1708_tp2h`. The Mayor took 3.8 s (facts, narrative and proposals). The documented manual baseline for the same memo is about 45 min (an estimate, D-027). Every number above comes from the facts and is checked.*
