# Phase 6 · one generated memo, for the human check (H1)

Run `run_20261127-1738_dev_txbl` (the committed live sample) · narrative source **llm** (model `qwen/qwen3.8-27b`, attempts 2).

Cross-check against the stats endpoint (`GET /api/runs/{run_id}/stats`):

| Variant | Exposures | Conversions | Rate |
|---|---|---|---|
| a_la_carte | 25 | 11 | 0.44 |
| combo_first | 15 | 12 | 0.8 |

---

# Mayor's memo · Combo-first menu · `run_20261127-1738_dev_txbl`

## Verdict

There is no official winner from Flagsmith yet, but the local mirror shows combo_first converted more, with overlapping credible intervals.

## Hypothesis

> If Kulhad Corner's menu leads with a featured, one-tap "Chai + Samosa ₹30" combo instead of listing items à la carte, more visitors will add something to their cart, because one bundled decision takes less effort than combining items — especially for budget-conscious and time-pressed visitors.

## Setup

- Environment **development** · mode live · 40 citizens · status completed
- Flag `stall_menu_layout`: a_la_carte (control) vs combo_first · metric `add_to_cart` (occurrence, higher is better) · split 50/50
- Citizens: model `qwen/qwen3.8-27b`, prompt `citizen-v2` (sha256 `6318c5796640…`), personas sha256 `035324f8a5ba…`
- Ran 2026-11-27T17:38:48.747417Z → 2026-11-27T17:43:52.877886Z (UTC)

## Results

### Flagsmith (official)

Not recorded yet. Fetch it with `flagtown results fetch run_20261127-1738_dev_txbl`, or type in the dashboard numbers with `flagtown results record run_20261127-1738_dev_txbl`.

### Local mirror (this run only)

| Variant | Exposures | Conversions | Rate | 95% credible interval (Beta(1,1) posterior) | Avg cart ₹ | Errors |
|---|---|---|---|---|---|---|
| a_la_carte | 25 | 11 | 44% | 26.6%–63.1% | 26.82 | 0 |
| combo_first | 15 | 12 | 80% | 54.4%–92.7% | 26.25 | 0 |

combo_first − a_la_carte: +36 points · P(combo_first converts better) 98.6% (local mirror, Beta(1,1) prior). Totals: 40 citizens, 0 excluded, 0 errors (errors never become decisions).

## By segment

| Segment | a_la_carte | combo_first |
|---|---|---|
| budget_students | n=7, too few | n=1, too few |
| slow_network | n=7, too few | n=4, too few |
| hindi_readers | n=7, too few | n=5, too few |

## Why

Citizens who saw a_la_carte often left because they were not hungry, over budget, or the page was slow, while those who saw combo_first left mainly because they were not hungry or it fit their budget; among those who added to cart, a_la_carte users cited fitting their budget and good value, whereas combo_first users cited fitting their budget, good value, and easy choice.

**Most surprising:** Some citizens believed the combo was cheaper than its parts, which is a false belief since the combo costs exactly what its parts cost.

- Top reasons, a_la_carte: fits_budget (15), not_hungry (8), good_value (7), over_budget (6), slow_page (6)
- Top reasons, combo_first: fits_budget (14), good_value (6), easy_choice (5), not_hungry (4), wants_coffee (3)

> “The combo is half my budget and gives me a proper snack.” — Imran Jacob (c0011, saw a_la_carte, add_to_cart; fits_budget, good_value, easy_choice)
>
> “I don't need food and want to save my money for later.” — Salman Mahapatra (c0002, saw a_la_carte, leave; not_hungry, fits_budget)
>
> “I have no plan to buy, so I am just browsing and will close it.” — Aftab Wadia (c0004, saw a_la_carte, leave; wants_coffee, other)
>
> “Coffee is my preference and the price fits my budget easily.” — Rutuja Parikh (c0001, saw combo_first, add_to_cart; wants_coffee, fits_budget, language_friendly)
>
> “I have ₹85 but don't want to spend it, and I'm not hungry enough to buy.” — Jaya Shinde (c0013, saw combo_first, leave; not_hungry, fits_budget)
>
> “Just the chai. It's cheap and I don't want to spend more than I need to.” — Zainab Mukherjee (c0003, saw combo_first, add_to_cart; fits_budget, not_hungry, easy_choice)

## Guardrail

- `felt_pushy` among decided citizens: a_la_carte 0% · combo_first 0%
- Budget: a_la_carte 0 repaired once, 0 still over · combo_first 0 repaired once, 0 still over (over-budget carts are errors, never decisions)
- 5 citizens believed the combo was cheaper; it costs the same as its parts (a_la_carte 4, combo_first 1).

## Caveats

These results come from synthetic citizens and are directional, not proof.

## Proposed actions

The proposals 'Create the follow-up flag stall_menu_layout_v2 (project-wide, off, no experiment)' and 'Turn the festival banner on in Development' each wait for a human to approve them.

- **Create the follow-up flag stall_menu_layout_v2 (project-wide, off, no experiment)** (`prop_20261127-2055_o6ia`, create_followup_flag, project (all environments, created off), risk medium, reversible)
  drinks_first answers not_hungry (9 citizens left giving it): drinks listed before snacks. budget_pick answers over_budget (6 citizens left giving it): a cheap single item (cutting chai or a samosa) shown first. lite_menu answers slow_page (5 citizens left giving it): a text-only menu for slow connections. Flagsmith features are project-wide, so stall_menu_layout_v2 will exist in every environment, Production included, switched off there too. That's why approving it needs "production" typed. Every variant starts at weight 0 and the flag starts off, so nobody sees any of them until someone sets up a new experiment.
  - `flagsmith feature create stall_menu_layout_v2 --value current_menu --description 'Follow-up to Combo-first menu. Each variant answers a top reason citizens gave for leaving: drinks_first for not_hungry, budget_pick for over_budget, lite_menu for slow_page. Off everywhere, every variant at weight 0, no experiment started.' --project 56798`
  - `flagsmith feature variant add stall_menu_layout_v2 --key drinks_first --value drinks_first --weight 0 --project 56798`
  - `flagsmith feature variant add stall_menu_layout_v2 --key budget_pick --value budget_pick --weight 0 --project 56798`
  - `flagsmith feature variant add stall_menu_layout_v2 --key lite_menu --value lite_menu --weight 0 --project 56798`
- **Turn the festival banner on in Development** (`prop_20261127-2055_lenf`, toggle_flag, development, risk low, reversible)
  The festival banner was off for this whole run, so no citizen could react to it. Turning it on for the next Development run tests whether it draws visitors in (the curious_banner reason) without touching either menu.
  - `flagsmith flag update stall_festival_banner --enable --yes --environment QiFB6LcQiRk6iZPvzjLaBB`

Approve with `flagtown mayor approve <id> --by <your name>` (it asks you to type the environment name, and "production" for anything that reaches Production) or `POST /api/mayor/proposals/<id>/approve`, then run it with `flagtown mayor execute <id>` (add `--dry-run` to preview).

---
*Memo `memo_20261127-2055_fg3b`. The Mayor took 3.6 s (facts, narrative and proposals). The documented manual baseline for the same memo is about 45 min (an estimate, D-027). Every number above comes from the facts and is checked.*
