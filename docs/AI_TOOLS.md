# AI tools used

Toggle Wars allows AI tools as long as they're disclosed (B2). This is everything AI in FlagTown,
both in how it was built and in what it runs.

## Building it

| Tool | Used for | Where to look |
|---|---|---|
| Claude Code (Claude Opus 5.5) | Pair-programming the whole project, phase by phase: backend, tests, the town UI and these docs. It worked against a human-written brief, with a test gate the human confirmed at the end of every phase | The brief, verbatim: [`CLAUDE.md`](../CLAUDE.md) · the prompts used: [`prompts/`](../prompts/README.md) · decisions: [DECISIONS.md](DECISIONS.md) · gate reports: [gates/](gates/) |

Commits carry no AI co-author line, at the author's request (D-011). The disclosure lives here.

## Running it

| Role | Model | Prompt | Frozen as |
|---|---|---|---|
| Citizens (Kulhad Corner) | `qwen/qwen3.8-27b` on Groq, temperature 0.7, max 300 tokens, JSON output | [`citizen_prompt.md`](../backend/flagtown/scenarios/kulhad_corner/citizen_prompt.md), version `citizen-v2` | sha256 `6318c5796640799ffced50fa5194d852784cb0066b1784ec8b9f329c28aa2b96` in [EXPERIMENT.md](EXPERIMENT.md), tag `preregistration` |
| Citizens (the second pack, QuickRecharge) | the same model | [`citizen_prompt.md`](../backend/flagtown/scenarios/data_recharge/citizen_prompt.md), version `recharge-v1` | used in tests and Development only |
| The Mayor's narrative | the same model | [`mayor_v2.md`](../backend/flagtown/agents/prompts/mayor_v2.md), version `mayor-v2` | every number it writes is checked against facts computed in code; failing memos are regenerated (twice at most), then replaced by a template |

The citizen prompt is identical for every variant and never mentions an experiment, variants or
a hypothesis (tested). The model sees a persona card and the page as text, nothing else. Each
decision is stored with the model that answered, the temperature, the prompt version and sha256,
the page snapshot's sha256, the latency and the token usage.

The `mock` provider (fixed rules, no model) exists only for tests and offline development. It
can't run in Production or Calibration (`IntegrityError`, tested).
