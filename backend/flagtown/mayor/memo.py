"""The Mayor's memo (B15.2): code-templated numbers, LLM-written narrative, and a number check.

The memo is a template filled from the facts. The tables and every figure in them come from
code. The LLM (prompt `mayor-v1`) writes four short narrative parts: verdict, why, caveats and
next steps. Then the memo is checked:
- every number in the **narrative** must be a numeric fact, written as is or as a rounding or
  percent form (0.6364 → 63.64 / 63.6 / 64), or a number a citizen quoted. Digits that only
  appear inside an id, a hash or a timestamp don't count;
- every number in the **whole memo** must appear somewhere in the facts;
- the narrative may not spell quantities out in words ("twice", "half", "thirty").
A memo that fails is regenerated, at most 2 more times, and the reasons are sent back. After
that, the narrative falls back to template sentences built from the facts. An LLM error also
falls back to the template. A brief never fails because the LLM did.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from string import Template
from typing import Any

import structlog
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from flagtown.core.errors import FlagTownError

log = structlog.get_logger("flagtown.mayor")

MAYOR_PROMPT_VERSION = "mayor-v1"
MAYOR_PROMPT_PATH = Path(__file__).resolve().parents[1] / "agents" / "prompts" / "mayor_v1.md"
MAX_REGENERATIONS = 2
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
THOUSANDS = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?")
NUMBER_WORDS = {
    *[
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
        "eleven",
        "twelve",
        "thirteen",
        "fourteen",
        "fifteen",
        "sixteen",
        "seventeen",
        "eighteen",
        "nineteen",
        "twenty",
        "thirty",
        "forty",
        "fifty",
        "sixty",
        "seventy",
        "eighty",
        "ninety",
        "hundred",
        "thousand",
        "million",
        "dozen",
        "percent",
        "twice",
        "double",
        "triple",
        "thrice",
        "half",
        "quarter",
    ],
}


# ---------------------------------------------------------------------- the number check


def _canon(token: str) -> str | None:
    try:
        return format(Decimal(token).normalize(), "f")
    except (InvalidOperation, ValueError):
        return None


def numbers_in(text: str) -> list[str]:
    """Every number written in `text`, canonical: "63.60" → "63.6", "1,200" → "1200"."""
    found: list[str] = []
    for match in NUMBER.findall(text):
        parts = [match.replace(",", "")] if THOUSANDS.fullmatch(match) else match.split(",")
        for part in parts:
            canon = _canon(part)
            if canon is not None:
                found.append(canon)
    return found


def _walk(value: Any):
    if isinstance(value, dict):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _walk(item)
    else:
        yield value


def _numeric_renderings(facts: dict[str, Any]) -> set[str]:
    """Every numeric fact as written, rounded to 0–2 decimals, and ×100 for fractions."""
    allowed: set[str] = set()
    for value in _walk(facts):
        if isinstance(value, bool) or not isinstance(value, int | float):
            continue
        renderings = [value] + ([value * 100] if 0 <= value <= 1 else [])
        for number in renderings:
            for digits in (0, 1, 2):
                canon = _canon(repr(round(float(number), digits)))
                if canon is not None:
                    allowed.add(canon)
    return allowed


def allowed_numbers(facts: dict[str, Any]) -> set[str]:
    """For the whole memo: numeric facts, plus digits in fact strings (ids, times, commands)."""
    return set(numbers_in(json.dumps(facts, ensure_ascii=False))) | _numeric_renderings(facts)


def narrative_allowed(facts: dict[str, Any]) -> set[str]:
    """For the LLM's narrative: numeric facts and numbers quoted by citizens. Digits that only
    happen to sit inside an id, a hash or a timestamp don't count."""
    allowed = _numeric_renderings(facts)
    quotes = facts.get("quotes") or {}
    groups = quotes.values() if isinstance(quotes, dict) else [quotes]  # by variant, or a list
    for group in groups:
        for quote in group:
            allowed.update(numbers_in(quote.get("final_thought") or ""))
    return allowed


def _violations(text: str, allowed: set[str]) -> list[str]:
    seen: list[str] = []
    for number in numbers_in(text):
        if number not in allowed and number not in seen:
            seen.append(number)
    return seen


def number_violations(text: str, facts: dict[str, Any]) -> list[str]:
    """Numbers in a finished memo that appear nowhere in the facts."""
    return _violations(text, allowed_numbers(facts))


def narrative_violations(text: str, facts: dict[str, Any]) -> list[str]:
    """Numbers in the LLM's narrative that aren't numeric facts (the stricter check)."""
    return _violations(text, narrative_allowed(facts))


def word_violations(text: str) -> list[str]:
    found: list[str] = []
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in NUMBER_WORDS and word not in found:
            found.append(word)
    return found


# ---------------------------------------------------------------------- narrative


@dataclass(frozen=True)
class Narrative:
    verdict: str
    why: str
    caveats: str
    next_steps: str

    def text(self) -> str:
        return "\n".join((self.verdict, self.why, self.caveats, self.next_steps))


class _NarrativeReply(BaseModel):
    model_config = ConfigDict(extra="ignore")

    verdict: str = Field(min_length=1, max_length=600)
    why: str = Field(min_length=1, max_length=1200)
    caveats: str = Field(min_length=1, max_length=800)
    next_steps: str = Field(min_length=1, max_length=600)


def _fmt(value: Any, suffix: str = "") -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{value}{suffix}"


def _reasons(rows: list[dict[str, Any]], limit: int = 3) -> str:
    return ", ".join(f"{r['tag']} ({r['count']})" for r in rows[:limit]) or "none recorded"


def template_narrative(facts: dict[str, Any]) -> Narrative:
    """Plain sentences built from the facts: the fallback when the LLM can't be used."""
    local, verdict = facts["local"], facts["verdict"]
    control, treatment = facts["experiment"]["control"], facts["experiment"]["treatment"]
    a, b = local["variants"][control], local["variants"][treatment]
    status = verdict["status"]
    if status in ("treatment_wins", "control_wins"):
        p = facts["official"]["win_probability_pct"].get(treatment)
        first = f"Flagsmith's official result favours {verdict['winner']}" + (
            f" (probability {treatment} is best: {_fmt(p, '%')})." if p is not None else "."
        )
    elif status == "no_clear_winner":
        first = "Flagsmith's official result shows no clear winner yet."
    elif status == "official_inconclusive":
        first = (
            "Flagsmith's result is recorded, but it has no probability of being best yet, so "
            "there's no official winner."
        )
    else:
        first = "No official Flagsmith result is recorded for this run yet."
    if local["diff_pp"] is not None:
        lean = verdict.get("local_lean")
        direction = f"leans {lean}" if lean else "shows no clear difference"
        first += (
            f" This run's local mirror {direction}: {treatment} converted {_fmt(b['rate_pct'], '%')} "
            f"against {_fmt(a['rate_pct'], '%')} for {control} (P({treatment} better) "
            f"{_fmt(local['prob_treatment_better_pct'], '%')})."
        )
    why = (
        f"Citizens who saw {control} most often cited {_reasons(local['top_reasons'][control])}; "
        f"those who saw {treatment} cited {_reasons(local['top_reasons'][treatment])}. "
        f"People who left {control} gave {_reasons(local['leave_reasons'][control], 2)}, and "
        f"people who left {treatment} gave {_reasons(local['leave_reasons'][treatment], 2)}."
    )
    caveats = (
        f"These are {facts['run']['population_size']} synthetic citizens, so the result is "
        "directional rather than proof: LLM citizens can be more rational than people. The "
        "official answer is Flagsmith's, and the local mirror only cross-checks it."
    )
    if (facts.get("official") or {}).get("pooled_with_other_runs"):
        caveats += " Flagsmith's counts cover every identity in the experiment, not only this run."
    next_steps = (
        "Each proposed action below waits for a human to approve it, and nothing runs until then."
    )
    return Narrative(first, why, caveats, next_steps)


# ---------------------------------------------------------------------- the template


def _variant_row(name: str, block: dict[str, Any]) -> str:
    interval = block.get("interval_pct")
    shown = f"{_fmt(interval[0], '%')}–{_fmt(interval[1], '%')}" if interval else "—"
    return (
        f"| {name} | {block['exposures']} | {block['conversions']} | "
        f"{_fmt(block.get('rate_pct'), '%')} | {shown} | {_fmt(block.get('avg_cart_value_inr'))} | "
        f"{block.get('errors', '—')} |"
    )


def render_memo(facts: dict[str, Any], narrative: Narrative) -> str:
    run, experiment, local = facts["run"], facts["experiment"], facts["local"]
    control, treatment = experiment["control"], experiment["treatment"]
    method = facts["method"]
    lines = [
        f"# Mayor's memo · {experiment['name']} · `{run['run_id']}`",
        "",
        "## Verdict",
        "",
        narrative.verdict,
        "",
        "## Hypothesis",
        "",
        f"> {experiment['hypothesis']}",
        "",
        "## Setup",
        "",
        f"- Environment **{run['environment']}** · mode {run['mode']} · "
        f"{run['population_size']} citizens · status {run['status']}",
        f"- Flag `{experiment['flag']}`: {control} (control) vs {treatment} · metric "
        f"`{experiment['metric_event']}` (occurrence, higher is better) · split {experiment['split']}",
        f"- Citizens: model `{run['model']}`, prompt `{run['prompt_version']}` "
        f"(sha256 `{run['prompt_sha12']}…`), personas sha256 `{run['persona_sha12']}…`",
        f"- Ran {run['started_at']} → {run['ended_at']} (UTC)",
        "",
        "## Results",
        "",
        "### Flagsmith (official)",
        "",
    ]
    official = facts.get("official")
    if not official:
        lines += [
            "Not recorded yet. Fetch it with `flagtown results fetch "
            f"{run['run_id']}`, or type in the dashboard numbers with `flagtown results record "
            f"{run['run_id']}`.",
            "",
        ]
    else:
        lines += [
            f"Source: **{official['source']}** · recorded {official['recorded_at']}"
            + (f" · as of {official['as_of']}" if official.get("as_of") else "")
            + (
                f" · final: {'yes' if official.get('is_final') else 'no'}"
                if official.get("is_final") is not None
                else ""
            ),
            "",
            "| Variant | Exposures | Conversions | Rate | Credible interval |",
            "|---|---|---|---|---|",
        ]
        for name, block in official["variants"].items():
            interval = block.get("interval_pct")
            shown = f"{_fmt(interval[0], '%')}–{_fmt(interval[1], '%')}" if interval else "—"
            lines.append(
                f"| {name} | {_fmt(block['exposures'])} | {_fmt(block['conversions'])} | "
                f"{_fmt(block['rate_pct'], '%')} | {shown} |"
            )
        if official["win_probability_pct"]:
            shown = ", ".join(
                f"{k} {_fmt(v, '%')}" for k, v in official["win_probability_pct"].items()
            )
            lines += ["", f"Probability of being best: {shown}."]
        lines.append("")
    lines += [
        "### Local mirror (this run only)",
        "",
        f"| Variant | Exposures | Conversions | Rate | {method['interval_level_pct']}% interval "
        f"({method['interval']}) | Avg cart ₹ | Errors |",
        "|---|---|---|---|---|---|---|",
        _variant_row(control, local["variants"][control]),
        _variant_row(treatment, local["variants"][treatment]),
        "",
    ]
    if local["diff_pp"] is not None:
        sign = "+" if local["diff_pp"] >= 0 else "−"
        lines += [
            f"{treatment} − {control}: {sign}{_fmt(abs(local['diff_pp']))} points · "
            f"P({treatment} converts better) {_fmt(local['prob_treatment_better_pct'], '%')} "
            f"(local mirror, {method['prior']} prior). "
            f"Totals: {local['totals']['citizens']} citizens, {local['totals']['excluded']} excluded, "
            f"{local['totals']['errors']} errors (errors never become decisions).",
            "",
        ]
    lines += [
        "## By segment",
        "",
        f"| Segment | {control} | {treatment} |",
        "|---|---|---|",
    ]
    for name, block in local["segments"].items():
        cells = [
            f"{block[v]['conversions']}/{block[v]['exposures']} ({_fmt(block[v]['rate_pct'], '%')})"
            for v in (control, treatment)
        ]
        lines.append(f"| {name} | {cells[0]} | {cells[1]} |")
    lines += ["", "## Why", "", narrative.why, ""]
    for v in (control, treatment):
        lines.append(f"- Top reasons, {v}: {_reasons(local['top_reasons'][v], 5)}")
    lines.append("")
    for v in (control, treatment):
        for quote in facts["quotes"][v]:
            lines.append(
                f"> “{quote['final_thought']}” — {quote['name']} ({quote['citizen_id']}, saw {v}, "
                f"{quote['decision']}; {', '.join(quote['reason_tags'])})"
            )
            lines.append(">")
    if lines[-1] == ">":
        lines.pop()
    pushy = local["guardrail"]["felt_pushy_pct"]
    over = local["quality"]["over_budget_carts"]
    lines += [
        "",
        "## Guardrail",
        "",
        f"- `felt_pushy` among decided citizens: {control} {_fmt(pushy[control], '%')} · "
        f"{treatment} {_fmt(pushy[treatment], '%')}",
        f"- Carts over the citizen's own budget (counted, never corrected): {control} "
        f"{_fmt(over[control])} · {treatment} {_fmt(over[treatment])}",
        "",
        "## Caveats",
        "",
        narrative.caveats,
        "",
        "## Proposed actions",
        "",
        narrative.next_steps,
        "",
    ]
    for item in facts.get("proposals") or []:
        lines += [
            f"- **{item['title']}** (`{item['id']}`, {item['kind']}, {item['environment']}, risk "
            f"{item['risk']}, {'reversible' if item['reversible'] else 'not reversible'})",
            f"  {item['rationale']}",
        ]
        lines += [f"  - `{command}`" for command in item["commands"]]
    if facts.get("proposals"):
        lines += [
            "",
            "Approve with `flagtown mayor approve <id> --by <your name>` (it asks you to type the "
            "environment name) or `POST /api/mayor/proposals/<id>/approve`, then run it with "
            "`flagtown mayor execute <id>` (add `--dry-run` to preview).",
        ]
    mayor = facts.get("mayor") or {}
    if mayor:
        lines += [
            "",
            "---",
            f"*Memo `{facts.get('memo_id')}`. The Mayor took {_fmt(mayor.get('duration_s'))} s "
            f"(facts, narrative and proposals). The documented manual baseline for the same memo "
            f"is about {mayor.get('manual_baseline_min')} min (an estimate, D-027). Every number "
            "above comes from the facts and is checked.*",
        ]
    return "\n".join(lines).rstrip("\n") + "\n"


# ---------------------------------------------------------------------- the LLM writer


@dataclass(frozen=True)
class MayorPrompt:
    version: str
    system: str
    user_template: str
    sha256: str

    @classmethod
    def load(cls, path: Path = MAYOR_PROMPT_PATH) -> MayorPrompt:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        system = text.split("=== system ===", 1)[1].split("=== user ===", 1)[0].strip()
        user = text.split("=== user ===", 1)[1].strip("\n")
        return cls(MAYOR_PROMPT_VERSION, system, user, hashlib.sha256(raw).hexdigest())

    def messages(self, facts: dict[str, Any]) -> list[dict[str, str]]:
        compact = {k: v for k, v in facts.items() if k not in ("mayor", "memo_id")}
        return [
            {"role": "system", "content": self.system},
            {
                "role": "user",
                "content": Template(self.user_template).substitute(
                    facts=json.dumps(compact, ensure_ascii=False, separators=(",", ":"))
                ),
            },
        ]


@dataclass
class MemoDraft:
    markdown: str
    narrative: Narrative
    source: str  # llm | template_fallback | template
    model: str | None = None
    attempts: int = 0
    rejections: list[dict[str, Any]] = field(default_factory=list)
    tokens: int = 0  # LLM tokens spent on this memo, every attempt included


class MemoWriter:
    def __init__(self, llm: Any | None, prompt: MayorPrompt | None = None) -> None:
        self.llm = llm
        self.prompt = prompt or MayorPrompt.load()

    def template(self, facts: dict[str, Any], source: str = "template") -> MemoDraft:
        narrative = template_narrative(facts)
        return MemoDraft(render_memo(facts, narrative), narrative, source)

    async def write(
        self, facts: dict[str, Any], *, use_llm: bool, allow_fallback: bool = False
    ) -> MemoDraft:
        if not use_llm or self.llm is None:
            return self.template(facts)
        messages = self.prompt.messages(facts)
        rejections: list[dict[str, Any]] = []
        model = None
        tokens = 0
        for attempt in range(1, MAX_REGENERATIONS + 2):
            try:
                reply = await self.llm.chat_json(
                    messages, max_tokens=600, temperature=0.3, allow_fallback=allow_fallback
                )
            except FlagTownError as exc:  # LLM down or out of budget: the template still works
                rejections.append({"attempt": attempt, "reason": f"llm_error: {exc}"[:300]})
                log.warning("mayor.llm_error", attempt=attempt, error=str(exc)[:200])
                break
            model = reply.model
            tokens += int((reply.usage or {}).get("total_tokens") or 0)
            try:
                narrative = Narrative(
                    **_NarrativeReply.model_validate_json(reply.content).model_dump()
                )
            except (ValidationError, ValueError) as exc:
                problem = f"the reply isn't the JSON object asked for ({str(exc)[:200]})"
                rejections.append({"attempt": attempt, "reason": problem})
            else:
                markdown = render_memo(facts, narrative)
                bad_numbers = narrative_violations(narrative.text(), facts)
                for number in number_violations(markdown, facts):
                    if number not in bad_numbers:
                        bad_numbers.append(number)
                bad_words = word_violations(narrative.text())
                if not bad_numbers and not bad_words:
                    return MemoDraft(markdown, narrative, "llm", model, attempt, rejections, tokens)
                problem = (
                    (f"numbers not in FACTS: {', '.join(bad_numbers)}. " if bad_numbers else "")
                    + (f"quantities in words: {', '.join(bad_words)}." if bad_words else "")
                ).strip()
                rejections.append({"attempt": attempt, "reason": problem})
            log.info("mayor.memo_rejected", attempt=attempt, reason=rejections[-1]["reason"][:200])
            messages = [
                *messages,
                {"role": "assistant", "content": reply.content},
                {
                    "role": "user",
                    "content": f"That can't be used: {rejections[-1]['reason']} Write it again, "
                    "using only numbers that appear in FACTS (or none), with no quantities in "
                    "words. Reply with ONLY the JSON object.",
                },
            ]
        draft = self.template(facts, "template_fallback")
        draft.model, draft.attempts, draft.rejections = model, len(rejections), rejections
        draft.tokens = tokens
        return draft
