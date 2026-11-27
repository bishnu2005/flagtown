# AI tools used

Toggle Wars allows AI tools if they're disclosed (B2). Here's what this project uses.

| Tool | Used for | Where to look |
|---|---|---|
| Claude Code (Claude Opus 5.5) | Pair-programming the backend phase by phase. It wrote the code, tests and docs against a human-written brief and a test gate for every phase. | The brief: [`CLAUDE.md`](../CLAUDE.md) · decisions: [`DECISIONS.md`](DECISIONS.md) · gate reports: [`gates/`](gates/) |
| LLM citizens (provider and model set in Phase 4) | Role-playing synthetic visitors who read the menu and decide | Prompt: `backend/flagtown/agents/prompts/citizen_v1.md` (Phase 4), frozen in [`EXPERIMENT.md`](EXPERIMENT.md) |
| LLM Mayor (Phase 6) | Writing the memo's narrative around numbers computed in code | Prompt: `backend/flagtown/agents/prompts/mayor_v1.md` (Phase 6) |

AI help is disclosed here, in this file. Commits carry no AI co-author line, at the author's request (see `DECISIONS.md` D-011).
