"""The Mayor's facts (B15.1): every number the memo states, computed here in code.

- **Local mirror** (this run only): per-variant exposures, conversions and rates, with a 95%
  **Beta(1,1) posterior credible interval** per rate to match Flagsmith's Bayesian reporting
  (D-029). Also the difference in percentage points, and P(combo_first converts better) from the
  same posteriors (exact, no sampling). Cells with fewer than 10 citizens are flagged `small`;
  the memo shows them as "n=k, too few" instead of a percentage.
- Segments, reasons, guardrail, data quality (over-budget repairs and errors), and how many
  citizens believed the combo was cheaper. It isn't: it costs exactly what its parts cost.
- **Official**: the latest Flagsmith result recorded for the run, fetched from Flagsmith's API
  or typed in from the dashboard. It's always labelled with its source.
- **Quotes**: up to 3 per variant, picked by fixed rules (no randomness, no confidence, which is
  uninformative per D-028). Quotes with an over-budget cart or a contradiction of the citizen's
  own traits are never picked. A false price claim is labelled.
- **Verdict**: decided here, not by the LLM. Flagsmith's P(best) ≥ 95% calls a winner. Without
  an official result, the verdict is "awaiting the official result", plus the local direction.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Iterable
from typing import Any

from flagtown.core.scenario import Scenario
from flagtown.experiment import variants_of
from flagtown.personas.schema import Persona
from flagtown.sim.realism import bundle_word, claims_bundle_saves_money, contradictions
from flagtown.sim.segments import SEGMENTS
from flagtown.sim.stats import Outcome, compute_stats
from flagtown.store.models import FlagsmithResultRow, RunRow

DECISIVE = 0.95  # P(best) needed to call a winner


MIN_N = 10  # below this, a rate is shown as "n=k, too few" (D-029)


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    tiny, eps = 1e-300, 3e-15
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 500):
        m2 = 2 * m
        for numerator in (
            m * (b - m) * x / ((qam + m2) * (a + m2)),
            -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2)),
        ):
            d = 1.0 + numerator * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + numerator / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < eps:
            break
    return h


def beta_cdf(x: float, a: float, b: float) -> float:
    """The regularised incomplete beta function I_x(a, b): the CDF of Beta(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def beta_quantile(p: float, a: float, b: float) -> float:
    low, high = 0.0, 1.0
    for _ in range(80):  # bisection: 2^-80 is far below anything the memo prints
        mid = (low + high) / 2
        if beta_cdf(mid, a, b) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def credible_interval(x: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """The central `level` credible interval of the rate's Beta(1 + x, 1 + n − x) posterior."""
    if not 0 <= x <= n:
        raise ValueError(f"need 0 ≤ conversions ≤ exposures, got {x} of {n}")
    tail = (1 - level) / 2
    return beta_quantile(tail, 1 + x, 1 + n - x), beta_quantile(1 - tail, 1 + x, 1 + n - x)


def _log_beta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def prob_b_beats_a(a_x: int, a_n: int, b_x: int, b_n: int) -> float:
    """P(p_B > p_A) with independent Beta(1 + x, 1 + n − x) posteriors, in closed form.

    Σ_{i=0}^{α_B − 1} B(α_A + i, β_A + β_B) / ((β_B + i) · B(1 + i, β_B) · B(α_A, β_A))
    """
    for x, n in ((a_x, a_n), (b_x, b_n)):
        if not 0 <= x <= n:
            raise ValueError(f"need 0 ≤ conversions ≤ exposures, got {x} of {n}")
    alpha_a, beta_a = 1 + a_x, 1 + a_n - a_x
    alpha_b, beta_b = 1 + b_x, 1 + b_n - b_x
    total = 0.0
    for i in range(alpha_b):
        total += math.exp(
            _log_beta(alpha_a + i, beta_a + beta_b)
            - math.log(beta_b + i)
            - _log_beta(1 + i, beta_b)
            - _log_beta(alpha_a, beta_a)
        )
    return min(1.0, max(0.0, total))


def pct(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(value * 100, digits)


def _counts(rows: Iterable[Outcome], *, decision: str | None = None) -> Counter[str]:
    return Counter(
        tag
        for r in rows
        if r.status == "decided" and (decision is None or r.decision == decision)
        for tag in r.reason_tags
    )


def pick_quotes(
    outcomes: list[Outcome],
    people: dict[str, Persona],
    variant: str,
    limit: int = 3,
    bundle: str | None = "combo",
) -> list[dict[str, Any]]:
    """Up to `limit` quotes by fixed rules:

    1. a conversion citing the variant's top reason,
    2. a leave citing the top leave reason,
    3. then the lowest citizen ids not yet used.
    It never picks a decision whose cart is over the citizen's budget, or whose thoughts
    contradict the citizen's own traits (D-029). Confidence plays no part (D-028).
    """

    def usable(o: Outcome) -> bool:
        person = people.get(o.citizen_id)
        if person is None:
            return False
        if o.decision == "add_to_cart" and o.cart_value_inr > person.traits.budget_inr:
            return False
        return not contradictions(o, person.traits)

    decided = sorted(
        (
            o
            for o in outcomes
            if o.status == "decided" and o.variant == variant and o.final_thought and usable(o)
        ),
        key=lambda o: o.citizen_id,
    )
    chosen: list[Outcome] = []

    def take(candidates: Iterable[Outcome]) -> None:
        for o in candidates:
            if o not in chosen:
                chosen.append(o)
                return

    top = _counts(decided).most_common(1)
    if top:
        take(o for o in decided if o.decision == "add_to_cart" and top[0][0] in o.reason_tags)
    top_leave = _counts(decided, decision="leave").most_common(1)
    if top_leave:
        take(o for o in decided if o.decision == "leave" and top_leave[0][0] in o.reason_tags)
    for o in decided:
        if len(chosen) >= limit:
            break
        take([o])
    return [
        {
            "citizen_id": o.citizen_id,
            "name": people[o.citizen_id].name,
            "variant": variant,
            "decision": o.decision,
            "final_thought": o.final_thought,
            "reason_tags": o.reason_tags,
            "false_price_claim": claims_bundle_saves_money(o, bundle),
        }
        for o in chosen[:limit]
    ]


def _surprise(outcomes: list[Outcome], control: str, treatment: str) -> dict[str, Any] | None:
    """The reason tag whose share differs most between the two menus (template fallback)."""
    decided = {
        v: [o for o in outcomes if o.status == "decided" and o.variant == v]
        for v in (control, treatment)
    }
    if not decided[control] or not decided[treatment]:
        return None
    counts = {v: _counts(rows) for v, rows in decided.items()}
    best = None
    for tag in sorted(set(counts[control]) | set(counts[treatment])):
        a, b = counts[control][tag], counts[treatment][tag]
        if a + b < 2:
            continue
        gap = abs(a / len(decided[control]) - b / len(decided[treatment]))
        if best is None or gap > best[0]:
            best = (gap, tag, a, b)
    if best is None:
        return None
    _, tag, a, b = best
    return {
        "tag": tag,
        "counts": {control: a, treatment: b},
        "decided": {control: len(decided[control]), treatment: len(decided[treatment])},
    }


def _official(result: FlagsmithResultRow | None, local_exposures: int) -> dict[str, Any] | None:
    if result is None:
        return None
    payload = json.loads(result.payload_json)
    variants = {}
    exposures_total = 0
    for name, block in (payload.get("variants") or {}).items():
        exposures_total += int(block.get("exposures") or 0)
        rate = block.get("conversion_rate")
        if rate is None and block.get("exposures"):
            rate = block["conversions"] / block["exposures"]
        interval = block.get("credible_interval")
        variants[name] = {
            "exposures": block.get("exposures"),
            "conversions": block.get("conversions"),
            "rate_pct": pct(rate),
            "interval_pct": [pct(interval[0]), pct(interval[1])] if interval else None,
        }
    win = payload.get("win_probability") or {}
    raw_results = (payload.get("raw") or {}).get("results") or {}
    return {
        "source": result.source,
        "recorded_at": result.recorded_at,
        "experiment_id": result.experiment_id,
        "variants": variants,
        "win_probability_pct": {k: pct(v) for k, v in win.items()},
        "winner": payload.get("winner"),
        "as_of": raw_results.get("as_of"),
        "is_final": raw_results.get("is_final"),
        "exposures_total": exposures_total,
        # Flagsmith counts every identity in the experiment, across runs
        "pooled_with_other_runs": exposures_total != local_exposures,
        "entered_by": payload.get("entered_by"),
        "notes": payload.get("notes"),
    }


def _verdict(
    official: dict[str, Any] | None, p_local: float | None, control: str, treatment: str
) -> dict[str, Any]:
    if official and official["win_probability_pct"].get(treatment) is not None:
        p = official["win_probability_pct"][treatment] / 100
        if p >= DECISIVE:
            return {"status": "treatment_wins", "winner": treatment, "basis": "flagsmith"}
        if p <= 1 - DECISIVE:
            return {"status": "control_wins", "winner": control, "basis": "flagsmith"}
        return {"status": "no_clear_winner", "winner": None, "basis": "flagsmith"}
    if official and official.get("winner") in (control, treatment):
        status = "treatment_wins" if official["winner"] == treatment else "control_wins"
        return {"status": status, "winner": official["winner"], "basis": "flagsmith"}
    lean = None
    if p_local is not None:
        if p_local >= DECISIVE:
            lean = treatment
        elif p_local <= 1 - DECISIVE:
            lean = control
    if official:  # recorded, but no probability of being best yet (< 50 identities per variation)
        return {
            "status": "official_inconclusive",
            "winner": None,
            "basis": "flagsmith",
            "local_lean": lean,
        }
    return {
        "status": "awaiting_official_result",
        "winner": None,
        "basis": "local_mirror",
        "local_lean": lean,
    }


def build_facts(
    run: RunRow,
    outcomes: list[Outcome],
    people: list[Persona],
    scenario: Scenario,
    *,
    result: FlagsmithResultRow | None = None,
    world: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """All facts for one run, in the run's own scenario (its experiment, variants, bundle)."""
    budgets = {p.citizen_id: p.traits.budget_inr for p in people}
    persons = {p.citizen_id: p for p in people}
    stats = compute_stats(outcomes, variants=scenario.variants, budgets=budgets)
    control, treatment = scenario.variants[0], scenario.variants[1]

    variants: dict[str, dict[str, Any]] = {}
    for v in scenario.variants:
        block = stats["variants"][v]
        low, high = credible_interval(block["conversions"], block["exposures"])
        variants[v] = {
            **block,
            "rate_pct": pct(block["conversion_rate"]),
            "interval_pct": [pct(low), pct(high)],
            "small": block["exposures"] < MIN_N,
        }
    a, b = variants[control], variants[treatment]
    both = a["exposures"] > 0 and b["exposures"] > 0
    p_better = (
        prob_b_beats_a(a["conversions"], a["exposures"], b["conversions"], b["exposures"])
        if both
        else None
    )
    diff_pp = round(b["rate_pct"] - a["rate_pct"], 1) if both else None
    overlap = (
        a["interval_pct"][0] <= b["interval_pct"][1]
        and b["interval_pct"][0] <= a["interval_pct"][1]
    )

    segments = {}
    for name in SEGMENTS:
        segments[name] = {
            v: {
                "conversions": s["conversions"],
                "exposures": s["exposures"],
                "rate_pct": pct(s["conversion_rate"]),
                "small": s["exposures"] < MIN_N,
            }
            for v, s in stats["segments"][name].items()
        }
    leave_reasons = {
        v: [
            {"tag": tag, "count": n}
            for tag, n in _counts(
                [o for o in outcomes if o.variant == v], decision="leave"
            ).most_common(5)
        ]
        for v in scenario.variants
    }
    pushy = stats["guardrail"]["felt_pushy_rate"]
    decided_by_variant = {
        v: sum(o.status == "decided" and o.variant == v for o in outcomes)
        for v in scenario.variants
    }
    word = bundle_word(scenario)
    experiment = scenario.experiment
    believers = {
        v: sum(
            o.status == "decided" and o.variant == v and claims_bundle_saves_money(o, word)
            for o in outcomes
        )
        for v in scenario.variants
    }
    official = _official(result, stats["totals"]["assigned"])
    world = world or {}
    changes = world.get("changes") or []
    initial_banner = (world.get("initial") or {}).get("festival_banner")
    final_banner = changes[-1]["festival_banner"] if changes else initial_banner
    return {
        "run": {
            "run_id": run.run_id,
            "environment": run.environment,
            "mode": run.mode,
            "status": run.status,
            "population_size": run.population_size,
            "model": run.model,
            "temperature": run.temperature,
            "prompt_version": run.prompt_version,
            "prompt_sha12": (run.prompt_sha256 or "")[:12] or None,
            "persona_sha12": (run.persona_sha256 or "")[:12] or None,
            "started_at": run.started_at,
            "ended_at": run.ended_at,
        },
        "experiment": {
            "name": experiment.name,
            "hypothesis": experiment.hypothesis,
            "flag": experiment.flag,
            "metric_event": experiment.metric_event,
            "split": experiment.split,
            "control": control,
            "treatment": treatment,
            "variants": [v.__dict__ for v in variants_of(scenario)],
            "scenario": scenario.key,
        },
        "bundle": (
            {"word": scenario.spec.bundle.word, "claim": scenario.spec.bundle.claim}
            if getattr(scenario, "spec", None) is not None and scenario.spec.bundle is not None
            else None
        ),
        "local": {
            "label": "local mirror",
            "totals": stats["totals"],
            "variants": variants,
            "diff_pp": diff_pp,
            "prob_treatment_better_pct": pct(p_better),
            "intervals_overlap": overlap,
            "segments": segments,
            "top_reasons": stats["top_reasons"],
            "leave_reasons": leave_reasons,
            "guardrail": {
                "felt_pushy_pct": {v: pct(r) for v, r in pushy.items()},
                "decided": decided_by_variant,
            },
            "bundle_cheaper_beliefs": {"total": sum(believers.values()), "by_variant": believers},
            "surprise": _surprise(outcomes, control, treatment),
            "quality": stats["quality"],
            "curious_banner": _counts(outcomes).get("curious_banner", 0),
        },
        "official": official,
        "quotes": {v: pick_quotes(outcomes, persons, v, bundle=word) for v in scenario.variants},
        "world": {"initial": initial_banner, "final": final_banner, "changes": len(changes)},
        "verdict": _verdict(official, p_better, control, treatment),
        "method": {
            "interval": "Beta(1,1) posterior",
            "interval_level_pct": 95,
            "min_n": MIN_N,
            "prior": "Beta(1,1)",
            "decisive_pct": 95,
            "hash": "sha256",
        },
    }
