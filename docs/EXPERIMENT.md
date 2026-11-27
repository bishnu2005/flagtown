# Experiment pre-registration: Combo-first menu

Frozen on 2026-11-28 03:00 IST, before the official Production run, and tagged `preregistration` in git.
Anything changed after this point means a new prompt version and a new run, documented in
docs/DECISIONS.md (A6).

## Hypothesis

> If Kulhad Corner's menu leads with a featured, one-tap "Chai + Samosa ₹30" combo instead of listing items à la carte, more visitors will add something to their cart, because one bundled decision takes less effort than combining items — especially for budget-conscious and time-pressed visitors.

## Design

| | |
|---|---|
| Flagsmith flag | `stall_menu_layout` (multivariate) |
| Control | `a_la_carte`, Flagsmith variation key `control`: Chai → Snacks → Combos, each item with Add |
| Treatment | `combo_first`, Flagsmith variation key `combo_first`: A "Today's pick ⭐" hero with the one-tap ₹30 combo, then Chai → Snacks |
| Primary metric | `add_to_cart`: occurrence, higher is better. The event name is case-sensitive, and `value` is the cart value in ₹ |
| Audience · rollout · split | everyone · 100% · 50/50 |
| Environment | Production, synthetic citizens only. Humans are never mixed in (Calibration has its own experiment) |
| Population | 400 synthetic citizens (personas v2), with identifiers that are new for this run (`ft-prod-<run>-<citizen>`) |

**Fairness.** Both variants show identical items at identical prices. The combo costs ₹30,
exactly cutting chai ₹15 + samosa ₹15, so there's no discount. Only order and prominence
differ. Nothing is pre-selected, and there are no timers or scarcity messages. The scenario pack
refuses any layout that breaks this (D-030).

**Citizens.** Each citizen is a real Flagsmith identity with its traits. It's assigned by
`get_experiment_flag`, which also records the exposure. It reads the page its variant rendered
and decides as an LLM in character, using the citizen-v2 prompt, which is identical for both
variants and never mentions any test. If a cart costs more than the citizen's budget, the
citizen gets one neutral repair, worded the same for both variants. A cart still over budget
is an error, never a decision (D-028). Conversions go to Flagsmith with `track_event`, under
the same identifier.

## Stopping rule

Process all 400 citizens and flush every event, then wait for Flagsmith's
result to settle. There's no stopping early on a lead. If the LLM allowance runs out mid-run,
the run pauses and resumes under the same run id, model and prompt (D-017). A resume with
anything changed is refused.

## Analyses

- **Primary:** Flagsmith's official result for `add_to_cart`: the credible interval and
  the probability that `combo_first` is best. A winner is called at ≥ 95%.
- **Local secondary analyses (labelled "local mirror"):**
  - conversion and Beta(1,1) credible intervals per variant;
  - average cart value;
  - conversion by segment (budget_students, slow_network, hindi_readers);
  - reason-tag distribution;
  - over-budget repairs and errors.
- **Guardrail:** the rate of the `felt_pushy` tag per variant.
- Cells with fewer than 10 citizens are reported as too few.

## Limitations

- Synthetic citizens are directional, not proof. LLMs may act more rationally than people,
  and tuning runs converted far more often than real visitors would.
- A calibration run with real humans, in a separate Flagsmith environment and experiment,
  checks the direction.
- A "no difference" result is a valid result and will be reported as one.

## Frozen values

These are read by the Gate 7 test, which compares them with the official run's run.json:

```json frozen
{
  "scenario": "kulhad_corner",
  "scenario_sha256": "0a11e9cd6609af38057791a4d18e19f4a868bba5fdbb87f687f92c176755e06e",
  "prompt_version": "citizen-v2",
  "prompt_sha256": "6318c5796640799ffced50fa5194d852784cb0066b1784ec8b9f329c28aa2b96",
  "prompt_render_sha256": "ebad06b51d5a9a7c15b583e8b822a181548040b29a8cbe0404993a8faaf25dbb",
  "model": "qwen/qwen3.8-27b",
  "temperature": 0.7,
  "max_tokens": 300,
  "llm_provider": "groq",
  "persona_file": "personas.v2.json",
  "persona_version": "v2",
  "persona_sha256": "035324f8a5bade99ad5afa70f345bd541e7f953939ff9b036bf33667418f4d95",
  "population": 400,
  "environment": "production",
  "flag": "stall_menu_layout",
  "metric_event": "add_to_cart",
  "variants": {
    "control": "a_la_carte",
    "treatment": "combo_first"
  }
}
```

- `scenario_sha256` hashes `backend/flagtown/scenarios/kulhad_corner/scenario.yaml`: page text,
  prices, layouts, persona-card lines, tags.
- `prompt_sha256` hashes `backend/flagtown/scenarios/kulhad_corner/citizen_prompt.md`.
- `prompt_render_sha256` hashes every message the 400 citizens would be sent, for both variants.
- The git tag `preregistration` marks the commit; the run's commit has to descend from it.
