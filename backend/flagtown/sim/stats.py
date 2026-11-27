"""Run statistics, labelled "local mirror" (B14). Flagsmith computes the official result.

Definitions (they mirror what Flagsmith counts):
- exposures: citizens enrolled on a variant (they got the experiment flag in a running
  experiment). Citizens who later errored still count, because Flagsmith recorded their exposure.
- conversions: decisions to add to cart. conversion_rate = conversions / exposures.
- errors: enrolled citizens whose decision failed. They're never turned into decisions.
- excluded: citizens Flagsmith didn't enrol (no variant).
- quality (per variant, data quality of LLM citizens):
  - over_budget_carts (D-024): conversions whose cart costs more than the citizen's budget.
    Since D-028 a final decision can't be over budget, so this only shows up in older data.
  - budget_repairs (D-028): citizens who needed the one neutral "that cart costs ₹X but you
    only have ₹Y" repair.
  - over_budget_errors (D-028): citizens still over budget after it. These are errors, never
    decisions.
- Confidence is stored with every decision but used nowhere here: the model's self-reported
  confidence is uninformative (D-028).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from statistics import mean
from typing import Any, Literal

from flagtown.sim.segments import SEGMENTS

DEFAULT_VARIANTS = ("a_la_carte", "combo_first")


@dataclass
class Outcome:
    """One citizen's visit in one run: what the engine records and the stats read."""

    citizen_id: str
    identifier: str
    status: Literal["decided", "excluded", "error"]
    segments: list[str] = field(default_factory=list)
    variant: str | None = None
    variant_key: str | None = None
    language: str | None = None
    banner_text: str | None = None
    decision: str | None = None
    items: list[str] = field(default_factory=list)
    cart_value_inr: int = 0
    glance_thought: str | None = None
    final_thought: str | None = None
    reason_tags: list[str] = field(default_factory=list)
    confidence: float | None = None
    latency_ms: int | None = None
    tracked: bool = False
    excluded_reason: str | None = None
    error_stage: str | None = None
    error_message: str | None = None
    snapshot_sha256: str | None = None
    snapshot_text: str | None = None
    model: str | None = None
    temperature: float | None = None
    prompt_version: str | None = None
    prompt_sha256: str | None = None
    usage: dict[str, Any] | None = None
    repairs: dict[str, int] | None = None  # repair messages the decider needed (D-028)
    created_at: str | None = None

    @property
    def converted(self) -> bool:
        return self.status == "decided" and self.decision == "add_to_cart"


def _variant_block(rows: list[Outcome], variant: str) -> dict[str, Any]:
    enrolled = [r for r in rows if r.variant == variant and r.status in ("decided", "error")]
    converted = [r for r in enrolled if r.converted]
    exposures = len(enrolled)
    return {
        "exposures": exposures,
        "conversions": len(converted),
        "conversion_rate": round(len(converted) / exposures, 4) if exposures else None,
        "avg_cart_value_inr": round(mean(r.cart_value_inr for r in converted), 2)
        if converted
        else None,
        "errors": sum(r.status == "error" for r in enrolled),
        "excluded": sum(r.status == "excluded" and r.variant == variant for r in rows),
    }


def _over_budget(
    rows: list[Outcome], variant: str, budgets: Mapping[str, int] | None
) -> int | None:
    if budgets is None:
        return None
    return sum(
        r.converted and r.variant == variant and r.cart_value_inr > budgets.get(r.citizen_id, 10**9)
        for r in rows
    )


def compute_stats(
    outcomes: list[Outcome],
    *,
    segment: str | None = None,
    variants: tuple[str, ...] = DEFAULT_VARIANTS,
    budgets: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """The local-mirror stats. `budgets` (citizen_id → ₹) enables the over-budget count."""
    rows = [r for r in outcomes if segment is None or segment in r.segments]
    decided = [r for r in rows if r.status == "decided"]
    by_segment = {"all": rows, **{s: [r for r in rows if s in r.segments] for s in SEGMENTS}}
    top_reasons = {}
    pushy = {}
    for v in variants:
        mine = [r for r in decided if r.variant == v]
        counts = Counter(tag for r in mine for tag in r.reason_tags)
        top_reasons[v] = [{"tag": tag, "count": n} for tag, n in counts.most_common(5)]
        pushy[v] = (
            round(sum("felt_pushy" in r.reason_tags for r in mine) / len(mine), 4) if mine else None
        )
    return {
        "label": "local mirror",
        "segment": segment or "all",
        "totals": {
            "citizens": len(rows),
            "assigned": sum(r.status in ("decided", "error") for r in rows),
            "decided": len(decided),
            "conversions": sum(r.converted for r in rows),
            "errors": sum(r.status == "error" for r in rows),
            "excluded": sum(r.status == "excluded" for r in rows),
            "untracked_conversions": sum(r.converted and not r.tracked for r in rows),
        },
        "variants": {v: _variant_block(rows, v) for v in variants},
        "segments": {
            name: {v: _variant_block(group, v) for v in variants}
            for name, group in by_segment.items()
        },
        "top_reasons": top_reasons,
        "guardrail": {"felt_pushy_rate": pushy},
        "quality": {
            "over_budget_carts": {v: _over_budget(rows, v, budgets) for v in variants},
            "budget_repairs": {
                v: sum(r.variant == v and (r.repairs or {}).get("budget", 0) > 0 for r in rows)
                for v in variants
            },
            "over_budget_errors": {
                v: sum(
                    r.variant == v and r.status == "error" and r.error_stage == "over_budget"
                    for r in rows
                )
                for v in variants
            },
        },
    }
