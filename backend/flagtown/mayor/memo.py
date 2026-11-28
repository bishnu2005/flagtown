"""The Mayor's memo (B15.2): code-templated numbers, LLM-written narrative, and a number check.

The memo is a template filled from the facts. The tables and every figure in them come from
code. The LLM (prompt `mayor-v1`) writes four short narrative parts: verdict, why, caveats and
next steps. Then the memo is checked:
- every number in the **narrative** must be a numeric fact, written as is or as a rounding or
  percent form (0.6364 → 63.64 / 63.6 / 64), or a number a citizen quoted. Digits that only
  appear inside an id, a hash or a timestamp don't count;
- every number in the **whole memo** must appear somewhere in the facts;
- the narrative may not spell quantities out in words ("twice", "half", "thirty"), may not
  overclaim ("strongly", "clearly", "proves"…) until Flagsmith calls a winner, and must say
  "credible intervals" (D-029); the verdict must be ONE sentence.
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

MAYOR_PROMPT_VERSION = "mayor-v2"
MAYOR_PROMPT_PATH = Path(__file__).resolve().parents[1] / "agents" / "prompts" / "mayor_v2.md"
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


def _plain(text: str) -> str:
    return re.sub(r"[_\-\s]+", " ", text.lower().replace("à", "a")).strip()


def verdict_direction(facts: dict[str, Any]) -> str | None:
    """The menu the verdict must name: Flagsmith's winner, else the local leader (None on a tie)."""
    verdict = facts["verdict"]
    if verdict["status"] in ("treatment_wins", "control_wins"):
        return verdict["winner"]
    diff = facts["local"].get("diff_pp")
    if not diff:
        return None
    control, treatment = facts["experiment"]["control"], facts["experiment"]["treatment"]
    return treatment if diff > 0 else control


def direction_missing(verdict_text: str, facts: dict[str, Any]) -> str | None:
    """The menu a verdict fails to name, if it gives no direction (D-029), else None."""
    needed = verdict_direction(facts)
    if needed is None or _plain(needed) in _plain(verdict_text):
        return None
    return needed


OVERCLAIM = re.compile(
    r"\b(?:strongly|clearly|decisively|significantly|conclusively|definitively|proves?|proven|"
    r"dominat\w*|outperform\w*|overwhelming\w*|strong (?:lead|evidence|signal|preference|result)|"
    r"confidence intervals?)\b",
    re.IGNORECASE,
)
DECIDED = ("treatment_wins", "control_wins")


def overclaim_violations(text: str, facts: dict[str, Any]) -> list[str]:
    """Certainty words the facts don't support (D-029).

    Until Flagsmith's official result calls a winner, the narrative must not say "strongly",
    "clearly", "proves" and the like. And the intervals are Bayesian *credible* intervals, never
    "confidence intervals".
    """
    found: list[str] = []
    for match in OVERCLAIM.finditer(text):
        word = match.group(0).lower()
        unsupported = (
            word.startswith("confidence interval") or facts["verdict"]["status"] not in DECIDED
        )
        if unsupported and word not in found:
            found.append(word)
    return found


# ---------------------------------------------------------------------- narrative


@dataclass(frozen=True)
class Narrative:
    verdict: str  # ONE sentence: the direction and its uncertainty
    why: str  # the two menus contrasted
    surprise: str  # the single most surprising pattern
    caveats: str
    next_steps: str

    def text(self) -> str:
        return "\n".join((self.verdict, self.why, self.surprise, self.caveats, self.next_steps))


class _NarrativeReply(BaseModel):
    model_config = ConfigDict(extra="ignore")

    verdict: str = Field(min_length=1, max_length=600)
    why: str = Field(min_length=1, max_length=1200)
    surprise: str = Field(min_length=1, max_length=600)
    caveats: str = Field(min_length=1, max_length=800)
    next_steps: str = Field(min_length=1, max_length=600)


SENTENCE_END = re.compile(r"[.!?](?=\s|$)")


def sentence_count(text: str) -> int:
    """Sentence ends, not counting decimal points ("63.6%") or a trailing ellipsis."""
    return len(SENTENCE_END.findall(text.strip())) or 1


def _fmt(value: Any, suffix: str = "") -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{value}{suffix}"


def plain_name(key: str) -> str:
    """A key as words for people: a_la_carte → "A la carte". Commands keep the key itself."""
    text = re.sub(r"[_\s]+", " ", str(key)).strip()
    return text[:1].upper() + text[1:]


def plain_words(key: str) -> str:
    """fits_budget → "fits budget"."""
    return re.sub(r"[_\s]+", " ", str(key)).strip()


DECISION_WORDS = {"add_to_cart": "bought", "leave": "left"}


def plainer(text: str, facts: dict[str, Any]) -> str:
    """Narrative text with raw keys (variants, reason tags, decisions) swapped for words."""
    experiment, local = facts["experiment"], facts["local"]
    words = {experiment["control"]: plain_name(experiment["control"])}
    words[experiment["treatment"]] = plain_name(experiment["treatment"])
    for rows in local.get("top_reasons", {}).values():
        words.update({row["tag"]: plain_words(row["tag"]) for row in rows})
    words.update({"add_to_cart": "add to cart"})
    for key in sorted(words, key=len, reverse=True):
        if "_" not in key:
            continue
        text = re.sub(rf"`?(?<![A-Za-z0-9_]){re.escape(key)}(?![A-Za-z0-9_])`?", words[key], text)
    return text


def _reasons(rows: list[dict[str, Any]], limit: int = 3) -> str:
    return (
        ", ".join(f"{plain_words(r['tag'])} ({r['count']})" for r in rows[:limit])
        or "none recorded"
    )


def rate_cell(conversions: int | None, n: int | None, rate_pct: float | None, min_n: int) -> str:
    """'c/n (r%)', or 'n=k, too few' when fewer than `min_n` citizens are behind it (D-029)."""
    if n is None:
        return "—"
    if n < min_n:
        return f"n={n}, too few"
    return f"{conversions}/{n} ({_fmt(rate_pct, '%')})"


def _verdict_sentence(facts: dict[str, Any]) -> str:
    """One sentence with the direction AND its uncertainty, from the facts (template)."""
    local, verdict, method = facts["local"], facts["verdict"], facts["method"]
    control, treatment = facts["experiment"]["control"], facts["experiment"]["treatment"]
    a, b = local["variants"][control], local["variants"][treatment]
    official = facts.get("official") or {}
    p_official = (official.get("win_probability_pct") or {}).get(treatment)
    status = verdict["status"]
    if status in ("treatment_wins", "control_wins"):
        if p_official is not None:
            return (
                f"Flagsmith's official result favours {verdict['winner']}: the probability that "
                f"{treatment} is the better menu is {_fmt(p_official, '%')}, past the "
                f"{method['decisive_pct']}% needed to call it."
            )
        return f"Flagsmith's official result names {verdict['winner']} as the winner."
    if status == "no_clear_winner":
        return (
            f"Flagsmith's official result has no clear winner yet: the probability that "
            f"{treatment} is better is {_fmt(p_official, '%')}, short of the "
            f"{method['decisive_pct']}% needed."
        )
    tail = (
        "and Flagsmith's result has no probability of being best yet."
        if status == "official_inconclusive"
        else "and Flagsmith has no official result yet."
    )
    if a["exposures"] == 0 or b["exposures"] == 0:
        return f"This run has no citizens on one of the menus, so there is no direction to report, {tail}"
    if a["small"] or b["small"]:
        left = b["conversions"] * a["exposures"]
        right = a["conversions"] * b["exposures"]
        if left == right:
            direction = "The two menus converted at the same rate here"
        else:
            direction = f"{treatment if left > right else control} converted more often here"
        return (
            f"{direction} ({b['conversions']} of {b['exposures']} on {treatment}, "
            f"{a['conversions']} of {a['exposures']} on {control}), but with fewer than "
            f"{method['min_n']} citizens on a menu that direction is too uncertain to trust, {tail}"
        )
    p_local = local["prob_treatment_better_pct"]
    if local["diff_pp"] == 0:
        return (
            f"Both menus converted at {_fmt(a['rate_pct'], '%')} in this run, so there is no "
            f"direction (P({treatment} better) {_fmt(p_local, '%')}), {tail}"
        )
    lead, other = (treatment, control) if local["diff_pp"] > 0 else (control, treatment)
    lead_rate = local["variants"][lead]["rate_pct"]
    other_rate = local["variants"][other]["rate_pct"]
    overlap = "overlap" if local["intervals_overlap"] else "do not overlap"
    return (
        f"In this run {lead} converted more often than {other} ({_fmt(lead_rate, '%')} vs "
        f"{_fmt(other_rate, '%')}), with a {_fmt(p_local, '%')} probability that {treatment} is "
        f"better and {method['interval_level_pct']}% credible intervals that {overlap}, so it is "
        f"directional, not proof, {tail}"
    )


def _surprise_sentence(facts: dict[str, Any]) -> str:
    local = facts["local"]
    control, treatment = facts["experiment"]["control"], facts["experiment"]["treatment"]
    found = local.get("surprise")
    if found:
        c, d = found["counts"], found["decided"]
        return (
            f"{found['tag']} came up {c[control]} times among the {d[control]} citizens who saw "
            f"{control}, against {c[treatment]} times among the {d[treatment]} who saw {treatment}."
        )
    bundle = facts.get("bundle")
    believers = local["bundle_cheaper_beliefs"]["total"]
    if bundle and believers:
        return f"{believers} citizens believed the {bundle['word']} was cheaper than it is."
    return "Nothing in particular stood out between the two menus in this run."


def template_narrative(facts: dict[str, Any]) -> Narrative:
    """Plain sentences built from the facts: the fallback when the LLM can't be used."""
    local = facts["local"]
    control, treatment = facts["experiment"]["control"], facts["experiment"]["treatment"]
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
    return Narrative(_verdict_sentence(facts), why, _surprise_sentence(facts), caveats, next_steps)


# ---------------------------------------------------------------------- the template


def _variant_row(name: str, block: dict[str, Any], min_n: int) -> str:
    if block["exposures"] < min_n:
        rate, shown = f"n={block['exposures']}, too few", "—"
    else:
        interval = block.get("interval_pct")
        rate = _fmt(block.get("rate_pct"), "%")
        shown = f"{_fmt(interval[0], '%')}–{_fmt(interval[1], '%')}" if interval else "—"
    return (
        f"| {plain_name(name)} | {block['exposures']} | {block['conversions']} | {rate} | {shown} | "
        f"{_fmt(block.get('avg_cart_value_inr'))} | {block.get('errors', '—')} |"
    )


def render_memo(facts: dict[str, Any], narrative: Narrative) -> str:
    run, experiment, local = facts["run"], facts["experiment"], facts["local"]
    control, treatment = experiment["control"], experiment["treatment"]
    method = facts["method"]
    min_n = method["min_n"]
    narrative = Narrative(
        **{key: plainer(value, facts) for key, value in narrative.__dict__.items()}
    )
    ref = run.get("ref") or run["run_id"]
    lines = [
        f"# Mayor's memo · {experiment['name']} · {run.get('label') or run['run_id']}",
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
        f"- Flag `{experiment['flag']}`: {plain_name(control)} (control) vs "
        f"{plain_name(treatment)} · measured by {plain_words(experiment['metric_event'])} ("
        + (
            f"`{experiment['metric_event']}`, "
            if plain_words(experiment["metric_event"]) != experiment["metric_event"]
            else ""
        )
        + f"occurrence, higher is better) · split {experiment['split']}",
        f"- Citizens: model `{run['model']}`, prompt `{run['prompt_version']}` "
        f"({method['hash']} `{run['prompt_sha12']}…`), personas {method['hash']} `{run['persona_sha12']}…`",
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
            f"Not recorded yet. Fetch it with `flagtown results fetch {ref}`, or type in the "
            f"dashboard numbers with `flagtown results record {ref}`.",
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
            n = block.get("exposures")
            interval = block.get("interval_pct")
            if n is not None and n < min_n:
                rate, shown = f"n={n}, too few", "—"
            else:
                rate = _fmt(block["rate_pct"], "%")
                shown = f"{_fmt(interval[0], '%')}–{_fmt(interval[1], '%')}" if interval else "—"
            lines.append(
                f"| {plain_name(name)} | {_fmt(n)} | {_fmt(block['conversions'])} | {rate} | "
                f"{shown} |"
            )
        if official["win_probability_pct"]:
            shown = ", ".join(
                f"{plain_name(k)} {_fmt(v, '%')}"
                for k, v in official["win_probability_pct"].items()
            )
            lines += ["", f"Probability of being best: {shown}."]
        lines.append("")
    lines += [
        "### Local mirror (this run only)",
        "",
        f"| Variant | Exposures | Conversions | Rate | {method['interval_level_pct']}% credible "
        f"interval ({method['interval']}) | Avg cart ₹ | Errors |",
        "|---|---|---|---|---|---|---|",
        _variant_row(control, local["variants"][control], min_n),
        _variant_row(treatment, local["variants"][treatment], min_n),
        "",
    ]
    small = local["variants"][control]["small"] or local["variants"][treatment]["small"]
    detail = ""
    if local["diff_pp"] is not None and not small:
        sign = "+" if local["diff_pp"] >= 0 else "−"
        detail = (
            f"{plain_name(treatment)} − {plain_name(control)}: {sign}"
            f"{_fmt(abs(local['diff_pp']))} points · P({plain_name(treatment)} converts better) "
            f"{_fmt(local['prob_treatment_better_pct'], '%')} "
            f"(local mirror, {method['prior']} prior). "
        )
    elif local["diff_pp"] is not None:
        detail = f"Fewer than {min_n} citizens on a menu, so no difference is shown. "
    totals = local["totals"]
    lines += [
        f"{detail}Totals: {totals['citizens']} citizens, {totals['excluded']} excluded, "
        f"{totals['errors']} errors (errors never become decisions).",
        "",
        "## By segment",
        "",
        f"| Segment | {plain_name(control)} | {plain_name(treatment)} |",
        "|---|---|---|",
    ]
    for name, block in local["segments"].items():
        cells = [
            rate_cell(block[v]["conversions"], block[v]["exposures"], block[v]["rate_pct"], min_n)
            for v in (control, treatment)
        ]
        lines.append(f"| {plain_name(name)} | {cells[0]} | {cells[1]} |")
    lines += ["", "## Why", "", narrative.why, "", f"**Most surprising:** {narrative.surprise}", ""]
    for v in (control, treatment):
        lines.append(f"- Top reasons, {plain_name(v)}: {_reasons(local['top_reasons'][v], 5)}")
    lines.append("")
    for v in (control, treatment):
        for quote in facts["quotes"][v]:
            bundle = facts.get("bundle")
            label = (
                f" (false price claim: the {bundle['word']} {bundle['claim']})"
                if quote.get("false_price_claim") and bundle
                else ""
            )
            decision = DECISION_WORDS.get(quote["decision"], plain_words(quote["decision"]))
            tags = ", ".join(plain_words(t) for t in quote["reason_tags"])
            lines.append(
                f"> “{quote['final_thought']}” — {quote['name']} ({quote['citizen_id']}, saw "
                f"{plain_name(v)}, {decision}; {tags}){label}"
            )
            lines.append(">")
    if lines[-1] == ">":
        lines.pop()
    pushy = local["guardrail"]["felt_pushy_pct"]
    decided = local["guardrail"]["decided"]
    quality = local["quality"]
    believers = local["bundle_cheaper_beliefs"]
    bundle = facts.get("bundle")

    def pushy_cell(v: str) -> str:
        n = decided[v]
        return f"n={n}, too few" if n < min_n else _fmt(pushy[v], "%")

    lines += [
        "",
        "## Guardrail",
        "",
        f"- Felt pushy, among citizens who decided: {plain_name(control)} "
        f"{pushy_cell(control)} · {plain_name(treatment)} {pushy_cell(treatment)}",
        f"- Budget: {plain_name(control)} {quality['budget_repairs'][control]} repaired once, "
        f"{quality['over_budget_errors'][control]} still over · {plain_name(treatment)} "
        f"{quality['budget_repairs'][treatment]} repaired once, "
        f"{quality['over_budget_errors'][treatment]} still over (over-budget carts are errors, "
        "never decisions)",
        *(
            [
                f"- {believers['total']} citizens believed the {bundle['word']} was cheaper; it "
                f"{bundle['claim']} ({plain_name(control)} {believers['by_variant'][control]}, "
                f"{plain_name(treatment)} {believers['by_variant'][treatment]})."
            ]
            if bundle
            else []
        ),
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
    states = {
        "new": "new, waiting for approval",
        "replacing": "new, replaces an earlier copy of the same suggestion",
        "pending": "proposed earlier, still waiting for approval",
        "approved": "approved earlier, not run yet",
    }
    for item in facts.get("proposals") or []:
        state = states.get(item.get("state", "new"), item.get("state", "new"))
        lines += [
            f"- **{item['title']}** ({plain_words(item['kind'])} · {item['environment']} · risk "
            f"{item['risk']} · {'reversible' if item['reversible'] else 'not reversible'} · "
            f"{state} · id `{item['id']}`)",
            f"  {item['rationale']}",
        ]
        lines += [f"  - `{command}`" for command in item["commands"]]
    for item in facts.get("proposals_not_repeated") or []:
        lines.append(f"- Not proposed again: {item['title']} ({item['why']}).")
    if facts.get("proposals"):
        lines += [
            "",
            "Approve with `flagtown mayor approve <id> --by <your name>` (it asks you to type the "
            'environment name, and "production" for anything that reaches Production) or '
            "`POST /api/mayor/proposals/<id>/approve`, then run it with "
            "`flagtown mayor execute <id>` (add `--dry-run` to preview).",
        ]
    mayor = facts.get("mayor") or {}
    if mayor:
        lines += [
            "",
            "---",
            f"*Memo `{facts.get('memo_id')}`. The Mayor took {_fmt(mayor.get('duration_s'))} s "
            f"(facts, narrative and proposals). The documented manual baseline for the same memo "
            f"is about {mayor.get('manual_baseline_min')} min (an estimate"
            + (
                f", {mayor['manual_baseline_decision']}"
                if mayor.get("manual_baseline_decision")
                else ""
            )
            + "). Every number "
            "above comes from the facts and is checked.*",
        ]
    return "\n".join(lines).rstrip("\n") + "\n"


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
                long_verdict = sentence_count(narrative.verdict) > 1
                overclaims = overclaim_violations(narrative.text(), facts)
                no_direction = direction_missing(narrative.verdict, facts)
                problems = (bad_numbers, bad_words, long_verdict, overclaims, no_direction)
                if not any(problems):
                    return MemoDraft(markdown, narrative, "llm", model, attempt, rejections, tokens)
                problem = (
                    (f"numbers not in FACTS: {', '.join(bad_numbers)}. " if bad_numbers else "")
                    + (f"quantities in words: {', '.join(bad_words)}. " if bad_words else "")
                    + ("the verdict must be ONE sentence. " if long_verdict else "")
                    + (
                        f"words the facts don't support: {', '.join(overclaims)} (Flagsmith has "
                        "not called a winner; and say 'credible intervals')."
                        if overclaims
                        else ""
                    )
                    + (
                        " the verdict must name which menu converted more (FACTS.local.diff_pp) "
                        "or Flagsmith's winner, as well as how uncertain that is."
                        if no_direction
                        else ""
                    )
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
