"""The variant-blind realism report (D-028): how believable a run's citizens were.

Prompt and persona tuning runs need a check on realism that can't steer them towards either
menu. So everything here is **pooled across variants**, and nothing in it says which menu did
better:
- the overall add_to_cart rate;
- the reason mix of the citizens who left;
- **contradictions**: thoughts that conflict with the citizen's own traits, e.g. "I'm starving"
  at hunger 1–2, "not hungry" at hunger 4–5, or "I only have ₹18" when the budget is ₹27;
- over-budget repairs and errors;
- thoughts claiming the scenario's bundle (Kulhad Corner's combo) **saves money**. It doesn't:
  it costs exactly what its parts cost.
The detectors are simple patterns, so they're a lower bound, not an audit. They're tested on
real phrasings from live runs.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from typing import Any

from flagtown.personas.schema import Persona, Traits
from flagtown.sim.stats import Outcome

NOT_HUNGRY = re.compile(
    r"\b(?:not (?:really |that |very |too |so |even )?hungry|no appetite|already ate|i'?m full|"
    r"just ate|stuffed)\b",
    re.IGNORECASE,
)
HUNGRY = re.compile(
    r"\b(?:starving|famished|ravenous|(?:so|really|very|too|quite|super|pretty) hungry|hungry)\b",
    re.IGNORECASE,
)
MONEY_CLAIM = re.compile(
    r"\b(?:only (?:have|got)|i have|i've got|i got|budget (?:is|of))\s*"
    r"(?:₹|rs\.?\s*|inr\s*)(\d+)",
    re.IGNORECASE,
)
SAVES_MONEY = re.compile(
    r"\b(?:sav(?:e|es|ing)\b(?!\s+(?:me\s+|us\s+|you\s+)?(?:time|effort|a trip))|cheaper|"
    r"discount(?:ed)?|bargain|(?:good|great|better) deal)",
    re.IGNORECASE,
)


def thoughts(outcome: Outcome) -> str:
    return " ".join(t for t in (outcome.glance_thought, outcome.final_thought) if t)


def contradictions(outcome: Outcome, traits: Traits) -> list[str]:
    """What the citizen said that conflicts with their own traits (hunger, money)."""
    text = thoughts(outcome)
    found: list[str] = []
    says_not_hungry = bool(NOT_HUNGRY.search(text))
    says_hungry = bool(HUNGRY.search(text)) and not says_not_hungry
    if says_hungry and traits.hunger_level <= 2:
        found.append("hunger: says hungry, but isn't really hungry")
    if says_not_hungry and traits.hunger_level >= 4:
        found.append("hunger: says not hungry, but is hungry")
    left_after = traits.budget_inr - outcome.cart_value_inr  # "I'll only have ₹12 left" is fine
    for match in MONEY_CLAIM.finditer(text):
        claimed = int(match.group(1))
        if claimed not in (traits.budget_inr, left_after):
            found.append(f"budget: says ₹{claimed}, has ₹{traits.budget_inr}")
    return found


def bundle_word(scenario: Any) -> str | None:
    """How citizens name the scenario's bundle ("combo"), or None if it has none."""
    bundle = getattr(getattr(scenario, "spec", None), "bundle", None)
    return bundle.word if bundle is not None else None


def claims_bundle_saves_money(outcome: Outcome, word: str | None = "combo") -> bool:
    """True when a thought says the bundle is cheaper or saves money (it never does)."""
    if not word:
        return False
    text = thoughts(outcome)
    mentions = re.search(rf"\b{re.escape(word)}\b", text, re.IGNORECASE)
    return bool(mentions and SAVES_MONEY.search(text))


def claims_combo_saves_money(outcome: Outcome) -> bool:
    return claims_bundle_saves_money(outcome, "combo")


def realism_report(
    outcomes: Iterable[Outcome], people: Iterable[Persona], *, bundle_word: str | None = "combo"
) -> dict[str, Any]:
    traits = {p.citizen_id: p.traits for p in people}
    rows = list(outcomes)
    decided = [o for o in rows if o.status == "decided"]
    enrolled = [o for o in rows if o.status in ("decided", "error")]
    leaves = [o for o in decided if o.decision == "leave"]
    conversions = sum(o.decision == "add_to_cart" for o in decided)
    flagged = []
    for o in decided:
        found = contradictions(o, traits[o.citizen_id]) if o.citizen_id in traits else []
        if found:
            flagged.append({"citizen_id": o.citizen_id, "found": found, "said": thoughts(o)})
    savers = [o for o in decided if claims_bundle_saves_money(o, bundle_word)]
    return {
        "label": "variant-blind realism report (pooled across both menus)",
        "citizens": len(rows),
        "decided": len(decided),
        "errors": sum(o.status == "error" for o in rows),
        "excluded": sum(o.status == "excluded" for o in rows),
        "add_to_cart_rate": round(conversions / len(enrolled), 4) if enrolled else None,
        "leave_reason_mix": [
            {"tag": tag, "count": n}
            for tag, n in Counter(t for o in leaves for t in o.reason_tags).most_common()
        ],
        "contradictions": {
            "citizens": len(flagged),
            "hunger": sum(any(f.startswith("hunger") for f in x["found"]) for x in flagged),
            "budget": sum(any(f.startswith("budget") for f in x["found"]) for x in flagged),
            "examples": flagged[:5],
        },
        "over_budget": {
            "repairs": sum((o.repairs or {}).get("budget", 0) > 0 for o in rows),
            "errors": sum(o.status == "error" and o.error_stage == "over_budget" for o in rows),
        },
        "bundle_word": bundle_word,
        "bundle_saves_money_claims": len(savers),
    }


HUNGER_WORDS = {
    1: "not really hungry",
    2: "not really hungry",
    3: "could eat",
    4: "hungry",
    5: "hungry",
}


def realism_markdown(report: dict[str, Any]) -> list[str]:
    rate = report["add_to_cart_rate"]
    c = report["contradictions"]
    leaves = ", ".join(f"{r['tag']} ({r['count']})" for r in report["leave_reason_mix"]) or "none"
    lines = [
        f"**Realism, {report['label']}:** add_to_cart rate "
        + (f"{rate:.0%}" if rate is not None else "—")
        + f" · {report['decided']} decided · {report['errors']} errors · "
        f"{report['excluded']} excluded",
        f"- Leave reasons: {leaves}",
        f"- Contradictions with the citizen's own traits: {c['citizens']} "
        f"(hunger {c['hunger']}, budget {c['budget']})",
        f"- Over budget: {report['over_budget']['repairs']} repaired once, "
        f"{report['over_budget']['errors']} still over (errors, never decisions)",
        *(
            [
                f"- Thoughts claiming the {report['bundle_word']} saves money (it doesn't): "
                f"{report['bundle_saves_money_claims']}"
            ]
            if report.get("bundle_word")
            else []
        ),
    ]
    for example in c["examples"]:
        lines.append(
            f"  - {example['citizen_id']}: {'; '.join(example['found'])}: “{example['said']}”"
        )
    return lines


def decisions_markdown(
    outcomes: Iterable[Outcome],
    people: Iterable[Persona],
    *,
    limit: int = 10,
    blind: bool = True,
    bundle_word: str | None = "combo",
) -> list[str]:
    """The first `limit` decided citizens by id (no hand-picking). With `blind`, no menu is shown."""
    persons = {p.citizen_id: p for p in people}
    decided = sorted((o for o in outcomes if o.status == "decided"), key=lambda o: o.citizen_id)
    lines: list[str] = []
    for o in decided[:limit]:
        p = persons[o.citizen_id]
        t = p.traits
        found = contradictions(o, t)
        repaired = (o.repairs or {}).get("budget", 0) > 0
        lines += [
            f"### {o.citizen_id} · {p.name} · {t.age}, {t.occupation.replace('_', ' ')}, "
            f"₹{t.budget_inr}, {HUNGER_WORDS[t.hunger_level]} ({t.hunger_level}/5), "
            f"{t.time_pressure} time pressure, {t.visit_intent.replace('_', ' ')}, "
            f"{t.tea_preference.replace('_', ' ')}, {t.network}, {t.preferred_language}",
            *([] if blind else [f"- Saw: **{o.variant}** ({o.language})"]),
            f"- Glance: “{o.glance_thought}”",
            f"- Decision: **{o.decision}** {o.items} → ₹{o.cart_value_inr}"
            + (" · needed the one budget repair" if repaired else ""),
            f"- Why: “{o.final_thought}” · tags {o.reason_tags}",
            *(["- ⚠️ " + "; ".join(found)] if found else []),
            *(
                [f"- ⚠️ claims the {bundle_word} saves money"]
                if claims_bundle_saves_money(o, bundle_word)
                else []
            ),
            "",
        ]
    return lines
