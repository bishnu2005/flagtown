# Prompts used

FlagTown was built with Claude Code (see [docs/AI_TOOLS.md](../docs/AI_TOOLS.md)). These are the
prompts behind it.

## The build brief

[`CLAUDE.md`](../CLAUDE.md) is the brief, saved verbatim at the start (Parts A–E): the product
spec, the phases and their gates, report formats and the "do not" list. Every phase was built
against it, and passed its gate before the next one started.

## Instructions given later in chat

Their effects are logged as decisions, with the reasoning:

| When | Instruction (summary) | Logged as |
|---|---|---|
| 27 Nov | Never add an AI co-author line to commits | D-011 |
| 27 Nov | Make the design generic: any A/B test, not just the case study | D-030 |
| 28 Nov | Variant-neutral realism fixes before pre-registration (budget check, plain-language persona card, `visit_intent`, confidence treated as uninformative, a variant-blind realism report). Print no per-variant results during tuning | D-028 |
| 28 Nov | Mayor fixes (project-wide follow-up flag, quote picker, "too few" below 10, a one-sentence verdict with direction and uncertainty, Beta(1,1) intervals, `stall_menu_layout_v2`, `results fetch` backed by a live test) | D-029 |
| 28 Nov | "complete all phases from here on … do not change anything in system just in the project folder … keep the generic design in the mind … then deal with the frontend part for the demo remember no mock data … no unnecesary metrics just the required information no "//"" | D-031, D-034 |

## Prompts the running system uses

| Prompt | File |
|---|---|
| Citizen, Kulhad Corner (`citizen-v2`, frozen) | [`citizen_prompt.md`](../backend/flagtown/scenarios/kulhad_corner/citizen_prompt.md) |
| Citizen, QuickRecharge (`recharge-v1`) | [`citizen_prompt.md`](../backend/flagtown/scenarios/data_recharge/citizen_prompt.md) |
| The Mayor's narrative (`mayor-v2`) | [`mayor_v2.md`](../backend/flagtown/agents/prompts/mayor_v2.md) |
