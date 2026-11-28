# Experiment pre-registration: Combo-first menu

Frozen again on 2026-11-28 15:37 IST, before the official Gemini run, and tagged `preregistration-v2` in git.
The first freeze (2026-11-28 03:00 IST, tag `preregistration`) is kept in git history.
Anything changed after this point means a new prompt version and a new run, documented in
docs/DECISIONS.md (A6).

## Why it was frozen a second time (D-040)

The first official run (Run 6, `qwen/qwen3.8-27b` via Groq) stopped at 156 of 400 citizens:
Groq's free tier allows 200,000 tokens a day for that model, and the rest would have taken
about 27 hours. Finishing it with a different model would mix two AI models in one experiment,
so Run 6 is set aside and reported only as stopped. Its results are never used. Nobody saw
them: its tables were blind while it ran, and FlagTown hides and refuses to report an unfinished
Production run.

The new official run changes only what had to change, and it was all decided before it starts:
- the model: `gemini-3.5-flash-lite` (Gemini's OpenAI-compatible API, reasoning effort
  `minimal`), for all 400 citizens;
- the prompt: `citizen-v3` adds "in English" to the two thought fields, so citizens write their
  thoughts in English whatever the page's language. It's identical for both variants, and the
  pages are byte-identical (all 32 page fingerprints are unchanged);
- the Flagsmith experiment: a new one, `Combo-first menu #2`, after experiment 1541 is ended, so
  Run 6's identities never share an experiment with the new run's.

Everything else (hypothesis, variants, fairness, metric, population, stopping rule, analyses) is
unchanged.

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
  "scenario_sha256": "f1bfde8f984a6e6ea13935b558e941ad2a14d79e0ddc7b6e80366523d94d6164",
  "prompt_version": "citizen-v3",
  "prompt_sha256": "3b685be4cb25fb3eb4be1f88a9480bd7bc6aa98b379da3fba6a50d92d6e0db10",
  "prompt_render_sha256": "ada253484de5659cda2721f299388e5323894b59f9469ef6d3e17b1fbfa34fe3",
  "model": "gemini-3.5-flash-lite",
  "temperature": 0.7,
  "max_tokens": 300,
  "llm_provider": "gemini",
  "llm_reasoning_effort": "minimal",
  "persona_file": "personas.v2.json",
  "persona_version": "v2",
  "persona_sha256": "035324f8a5bade99ad5afa70f345bd541e7f953939ff9b036bf33667418f4d95",
  "population": 400,
  "environment": "production",
  "flag": "stall_menu_layout",
  "experiment_name": "Combo-first menu #2",
  "metric_event": "add_to_cart",
  "variants": {
    "control": "a_la_carte",
    "treatment": "combo_first"
  },
  "tag": "preregistration-v2"
}
```

- `scenario_sha256` hashes `backend/flagtown/scenarios/kulhad_corner/scenario.yaml`: page text,
  prices, layouts, persona-card lines, tags.
- `prompt_sha256` hashes `backend/flagtown/scenarios/kulhad_corner/citizen_prompt.md`.
- `prompt_render_sha256` hashes every message the 400 citizens would be sent, for both variants.
- The git tag named in `tag` marks the commit; the run's commit has to descend from it, and the
  run must have entered the experiment named in `experiment_name`.
