"""Gate 6 · D-029 memo fixes:
- small cells read "n=k, too few";
- the verdict is ONE sentence that carries both the direction and the uncertainty;
- quotes never come from over-budget or self-contradicting decisions, and a false price claim
  is labelled;
- confidence plays no part;
- the project-wide follow-up flag needs "production" typed.
"""

from __future__ import annotations

import dataclasses
import json

import pytest
import respx
from support.api import check_error
from support.llm import LLM_URL, completion
from support.mayor import RUN_ID, dev_facts, run_row, store_run

from flagtown.mayor.analyze import build_facts, pick_quotes
from flagtown.mayor.memo import (
    MayorPrompt,
    plain_name,
    plainer,
    render_memo,
    sentence_count,
    template_narrative,
)
from flagtown.mayor.results import FlagsmithResultIn
from flagtown.personas.generator import load_personas
from flagtown.sim.stats import Outcome
from flagtown.stall.scenario import KULHAD_CORNER
from flagtown.store.models import FlagsmithResultRow

PEOPLE = load_personas()
PERSONS = {p.citizen_id: p for p in PEOPLE}
A, C = "a_la_carte", "combo_first"


def big_outcomes(n: int = 40) -> list[Outcome]:
    """n citizens, alternating menus; 60% of combo_first and 40% of a_la_carte add a ₹15 chai."""
    rows = []
    for i, person in enumerate(PEOPLE[:n]):
        variant = A if i % 2 == 0 else C
        k = i // 2
        converts = (k % 5 < 3) if variant == C else (k % 5 < 2)
        affordable = person.traits.budget_inr >= 15
        add = converts and affordable
        rows.append(
            Outcome(
                citizen_id=person.citizen_id,
                identifier=f"ft-dev-test-{person.citizen_id}",
                status="decided",
                variant=variant,
                decision="add_to_cart" if add else "leave",
                items=["cutting_chai"] if add else [],
                cart_value_inr=15 if add else 0,
                glance_thought="Let me look at the menu.",
                final_thought="A cutting chai is enough." if add else "Not for me today.",
                reason_tags=["fits_budget"] if add else ["no_time"],
                confidence=0.5,
                segments=[],
            )
        )
    return rows


def facts_for(outcomes, result=None, environment="development"):
    facts = build_facts(
        run_row(environment=environment), outcomes, PEOPLE, KULHAD_CORNER, result=result
    )
    facts["memo_id"], facts["proposals"], facts["mayor"] = "memo_test", [], {}
    return facts


def test_small_cells_read_too_few_and_large_cells_show_rates() -> None:
    small = render_memo(dev_facts(), template_narrative(dev_facts()))
    assert f"| {plain_name(A)} | 4 | 2 | n=4, too few | — |" in small  # plain names (D-036)
    assert "n=2, too few" in small  # segment cells too
    assert "Fewer than 10 citizens on a menu" in small
    facts = facts_for(big_outcomes())
    big = render_memo(facts, template_narrative(facts))
    block = facts["local"]["variants"][C]
    low, high = block["interval_pct"]
    assert (
        f"| {plain_name(C)} | 20 | {block['conversions']} | {block['rate_pct']:g}% | "
        f"{low:g}%–{high:g}% |" in big
    )
    assert "95% credible interval (Beta(1,1) posterior)" in big
    assert "too few" in big  # the small segment cells still say so


def official(win: float | None) -> FlagsmithResultRow:
    body = FlagsmithResultIn(
        variants={
            A: {"exposures": 200, "conversions": 80},
            C: {"exposures": 200, "conversions": 104},
        },
        win_probability={C: win} if win is not None else None,
    )
    return FlagsmithResultRow(
        run_id="x",
        source="entered_from_dashboard",
        payload_json=json.dumps(body.model_dump(mode="json")),
        recorded_at="2026-11-29T06:00:00.000000Z",
    )


@pytest.mark.parametrize(
    ("result", "outcomes", "direction", "uncertainty"),
    [
        (None, None, "converted more often here", "too uncertain to trust"),  # small n
        (None, "big", "converted more often than", "probability"),
        ("win", "big", "favours combo_first", "probability"),
        ("unclear", "big", "no clear winner", "short of the 95% needed"),
        ("no_inference", "big", "converted more often than", "no probability of being best yet"),
    ],
)
def test_the_verdict_is_one_sentence_with_direction_and_uncertainty(
    result, outcomes, direction, uncertainty
) -> None:
    row = {"win": official(0.97), "unclear": official(0.6), "no_inference": official(None)}.get(
        result
    )
    facts = dev_facts(result=row) if outcomes is None else facts_for(big_outcomes(), result=row)
    verdict = template_narrative(facts).verdict
    assert sentence_count(verdict) == 1, verdict
    assert direction in verdict and uncertainty in verdict, verdict


@respx.mock
def test_a_two_sentence_llm_verdict_is_regenerated(client) -> None:
    store_run(client.app.state.repo)
    good = {
        "verdict": "combo_first converted more often here, but this small run is too uncertain to call.",
        "why": "Each menu drew different reasons.",
        "surprise": "Some citizens believed the combo was cheaper than its parts.",
        "caveats": "These are synthetic citizens.",
        "next_steps": "The proposals wait for a human to approve them.",
    }
    two = {**good, "verdict": "No official winner yet. This run is small."}
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        side_effect=[completion(two), completion(good)]
    )
    memo = client.post(f"/api/mayor/brief/{RUN_ID}").json()["memo"]
    assert route.call_count == 2 and memo["source"] == "llm"
    assert "ONE sentence" in memo["facts"]["memo"]["rejections"][0]["reason"]
    assert plainer(good["verdict"], memo["facts"]) in memo["markdown"]  # plain names (D-036)


def test_quotes_skip_over_budget_and_contradicting_decisions_and_label_false_claims() -> None:
    rows = big_outcomes(20)
    hungry_low = next(
        p.citizen_id for p in PEOPLE[:20] if p.traits.hunger_level <= 2 and PEOPLE.index(p) % 2 == 1
    )
    over = next(
        p.citizen_id for p in PEOPLE[:20] if p.traits.budget_inr < 30 and PEOPLE.index(p) % 2 == 1
    )
    for i, o in enumerate(rows):
        if o.citizen_id == hungry_low:  # says hungry at hunger ≤ 2: a contradiction
            rows[i] = dataclasses.replace(
                o,
                final_thought="I'm starving, so the combo it is.",
                decision="add_to_cart",
                items=["combo_chai_samosa"],
                cart_value_inr=30,
                reason_tags=["fits_budget"],
            )
        elif o.citizen_id == over:  # older data: a cart over the citizen's budget
            rows[i] = dataclasses.replace(
                o,
                decision="add_to_cart",
                items=["combo_chai_samosa"],
                cart_value_inr=30,
                reason_tags=["fits_budget"],
                final_thought="The combo, please.",
            )
    claim = next(
        o.citizen_id for o in rows if o.variant == C and o.citizen_id not in (hungry_low, over)
    )
    rows = [
        dataclasses.replace(o, final_thought="The combo saves money, so yes.", reason_tags=["fits_budget"],
                            decision="add_to_cart", items=["cutting_chai"], cart_value_inr=15)
        if o.citizen_id == claim else o
        for o in rows
    ]  # fmt: skip
    quotes = pick_quotes(rows, PERSONS, C, limit=10)
    picked = {q["citizen_id"] for q in quotes}
    assert hungry_low not in picked and over not in picked
    labelled = {q["citizen_id"] for q in quotes if q["false_price_claim"]}
    assert labelled == {claim}
    facts = facts_for(rows)
    memo = render_memo(facts, template_narrative(facts))
    believers = facts["local"]["bundle_cheaper_beliefs"]["total"]
    assert believers >= 1
    assert (
        f"{believers} citizens believed the combo was cheaper; it costs the same as its parts"
        in memo
    )


def test_quotes_ignore_confidence() -> None:
    rows = big_outcomes(20)
    flipped = [dataclasses.replace(o, confidence=1 - (o.confidence or 0)) for o in rows]
    for variant in (A, C):
        assert pick_quotes(rows, PERSONS, variant) == pick_quotes(flipped, PERSONS, variant)


def test_the_project_wide_followup_needs_production_typed(client) -> None:
    store_run(client.app.state.repo)
    body = client.post(f"/api/mayor/brief/{RUN_ID}?use_llm=false").json()
    followup = next(p for p in body["proposals"] if p["kind"] == "create_followup_flag")
    assert followup["environment"] == "project (all environments, created off)"
    assert followup["risk"] == "medium"
    url = f"/api/mayor/proposals/{followup['id']}/approve"
    for payload in (
        {"approver": "asha"},
        {"approver": "asha", "confirm_environment": "development"},
    ):
        error = check_error(client.post(url, json=payload), 403, "confirmation_required")
        assert "project-wide" in error["message"]
    approved = client.post(url, json={"approver": "asha", "confirm_environment": "production"})
    assert approved.status_code == 200 and approved.json()["status"] == "approved"


def test_the_mayor_prompt_is_v2_and_asks_for_contrast_and_surprise() -> None:
    prompt = MayorPrompt.load()
    assert prompt.version == "mayor-v2" and len(prompt.sha256) == 64
    for phrase in (
        "exactly ONE sentence",
        "direction AND how uncertain",
        "contrast the two menus",
        "single most surprising pattern",
        "Never state a number that is not in FACTS",
    ):
        assert phrase in prompt.system, phrase


def test_overclaims_are_rejected_until_flagsmith_calls_a_winner() -> None:
    from flagtown.mayor.memo import overclaim_violations

    awaiting = dev_facts()
    text = "The data strongly favors combo_first, with overlapping confidence intervals."
    assert overclaim_violations(text, awaiting) == ["strongly", "confidence intervals"]
    assert (
        overclaim_violations(
            "It has no clear winner yet; the credible intervals overlap.", awaiting
        )
        == []
    )
    decided = dev_facts(result=official(0.99))
    assert decided["verdict"]["status"] == "treatment_wins"
    assert overclaim_violations("Flagsmith clearly favours combo_first.", decided) == []
    assert overclaim_violations("Its confidence interval is narrow.", decided) == [
        "confidence interval"
    ]
    for facts in (awaiting, decided):  # the template itself never overclaims
        assert overclaim_violations(template_narrative(facts).text(), facts) == []


@respx.mock
def test_an_overclaiming_llm_narrative_is_regenerated(client) -> None:
    store_run(client.app.state.repo)
    good = {
        "verdict": "combo_first converted more often here, but this small run is too uncertain to call.",
        "why": "Each menu drew different reasons.",
        "surprise": "Some citizens believed the combo was cheaper than its parts.",
        "caveats": "These are synthetic citizens.",
        "next_steps": "The proposals wait for a human to approve them.",
    }
    strong = {**good, "verdict": "The local data strongly favors combo_first."}
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        side_effect=[completion(strong), completion(good)]
    )
    memo = client.post(f"/api/mayor/brief/{RUN_ID}").json()["memo"]
    assert route.call_count == 2 and memo["source"] == "llm"
    assert "strongly" in memo["facts"]["memo"]["rejections"][0]["reason"]
    assert "strongly" not in memo["markdown"]


def test_a_verdict_must_name_the_direction() -> None:
    from flagtown.mayor.memo import direction_missing

    facts = facts_for(big_outcomes())
    lead = "combo_first" if facts["local"]["diff_pp"] > 0 else "a_la_carte"
    assert direction_missing("No official winner yet; the intervals overlap.", facts) == lead
    named = f"The {lead.replace('_', '-')} menu converted more here, but it is uncertain."
    assert direction_missing(named, facts) is None
    assert direction_missing(template_narrative(facts).verdict, facts) is None
    tied = facts_for(big_outcomes())
    tied["local"]["diff_pp"] = 0.0
    assert direction_missing("No difference yet.", tied) is None


@respx.mock
def test_a_verdict_without_a_direction_is_regenerated(client) -> None:
    store_run(client.app.state.repo)  # the fixture run: combo_first converted more often
    good = {
        "verdict": "combo_first converted more often here, but too few citizens to trust it.",
        "why": "Each menu drew different reasons.",
        "surprise": "Some citizens believed the combo was cheaper than its parts.",
        "caveats": "These are synthetic citizens.",
        "next_steps": "The proposals wait for a human to approve them.",
    }
    vague = {**good, "verdict": "There is no official winner yet and the intervals overlap."}
    route = respx.post(f"{LLM_URL}/chat/completions").mock(
        side_effect=[completion(vague), completion(good)]
    )
    memo = client.post(f"/api/mayor/brief/{RUN_ID}").json()["memo"]
    assert route.call_count == 2 and memo["source"] == "llm"
    assert "must name which menu" in memo["facts"]["memo"]["rejections"][0]["reason"]
