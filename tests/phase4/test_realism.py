"""Gate 4 (D-028) · the variant-blind realism report, and confidence left out of the stats."""

from __future__ import annotations

import dataclasses
import json

import pytest

from flagtown.personas.generator import generate
from flagtown.sim.realism import claims_combo_saves_money, contradictions, realism_report
from flagtown.sim.stats import Outcome, compute_stats

PEOPLE = generate(seed=42)
TRAITS = PEOPLE[0].traits


def said(final: str, glance: str = "", cart: int = 0, **extra) -> Outcome:
    return Outcome(
        citizen_id="c0001",
        identifier="ft-dev-test-c0001",
        status="decided",
        decision="add_to_cart" if cart else "leave",
        cart_value_inr=cart,
        glance_thought=glance,
        final_thought=final,
        **extra,
    )


@pytest.mark.parametrize(
    ("hunger", "text", "expected"),
    [
        (2, "Too hungry to eat just samosa.", ["hunger: says hungry, but isn't really hungry"]),
        (1, "I'm starving, give me everything.", ["hunger: says hungry, but isn't really hungry"]),
        (2, "I'm not hungry at all.", []),
        (5, "Not really hungry today.", ["hunger: says not hungry, but is hungry"]),
        (5, "I'm starving!", []),
        (3, "I'm hungry.", []),  # middle level: either claim is fine
    ],
)
def test_hunger_contradictions(hunger: int, text: str, expected: list[str]) -> None:
    assert (
        contradictions(said(text), TRAITS.model_copy(update={"hunger_level": hunger})) == expected
    )


def test_money_contradictions_allow_the_budget_and_what_is_left() -> None:
    traits = TRAITS.model_copy(update={"budget_inr": 27})
    assert contradictions(said("Combo is ₹30? I only have ₹27."), traits) == []
    assert contradictions(said("After this I only have ₹12.", cart=15), traits) == []
    assert contradictions(said("I only have ₹18 left."), traits) == ["budget: says ₹18, has ₹27"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I love that combo, it saves money and gives me my favorite snack.", True),
        ("Combo is a better deal than buying both.", True),
        ("The combo is cheaper than chai and samosa.", True),
        ("The combo is only 30 rupees, fits my budget, and saves me time.", False),
        ("Samosa is cheaper.", False),  # not about the combo
        ("The combo is good value.", False),  # an opinion, not a price claim
    ],
)
def test_combo_saves_money_claims(text: str, expected: bool) -> None:
    assert claims_combo_saves_money(said(text)) is expected


def test_the_report_is_variant_blind_and_counts_correctly() -> None:
    rows = [
        said("Too hungry to resist.", cart=15, variant="a_la_carte", reason_tags=["liked_item"]),
        said("The combo saves money.", cart=30, variant="combo_first", reason_tags=["good_value"]),
        said("Not today.", variant="a_la_carte", reason_tags=["over_budget", "no_time"]),
        said("Too slow.", variant="combo_first", reason_tags=["slow_page"]),
        Outcome("c0005", "x", "error", variant="combo_first", error_stage="over_budget",
                repairs={"json": 0, "items": 0, "budget": 1}),
        said("Just a chai.", cart=15, variant="combo_first", repairs={"json": 0, "items": 0, "budget": 1}),
    ]  # fmt: skip
    rows = [
        dataclasses.replace(r, citizen_id=p.citizen_id) for r, p in zip(rows, PEOPLE, strict=False)
    ]
    people = {p.citizen_id: p for p in PEOPLE}
    hungry_low = people[rows[0].citizen_id].traits.hunger_level <= 2
    report = realism_report(rows, PEOPLE)
    text = json.dumps(report)
    assert "a_la_carte" not in text and "combo_first" not in text  # nothing per variant
    assert report["add_to_cart_rate"] == round(3 / 6, 4)  # 3 carts of 6 enrolled
    assert report["leave_reason_mix"] == [
        {"tag": "over_budget", "count": 1},
        {"tag": "no_time", "count": 1},
        {"tag": "slow_page", "count": 1},
    ]
    assert report["over_budget"] == {"repairs": 2, "errors": 1}
    assert report["bundle_word"] == "combo" and report["bundle_saves_money_claims"] == 1
    assert report["contradictions"]["hunger"] == (1 if hungry_low else 0)


def test_confidence_is_left_out_of_the_stats() -> None:
    rows = [
        said("ok", cart=15, variant="a_la_carte", confidence=0.1, reason_tags=["fits_budget"]),
        said("no", variant="combo_first", confidence=0.9, reason_tags=["not_hungry"]),
    ]
    changed = [dataclasses.replace(r, confidence=1 - (r.confidence or 0)) for r in rows]
    assert compute_stats(rows) == compute_stats(changed)
    assert "confidence" not in json.dumps(compute_stats(rows))


def test_the_cli_table_is_variant_blind_for_tuning_runs() -> None:
    """D-028: live Development runs are tuning runs, so the live table pools both menus."""
    from types import SimpleNamespace

    from rich.console import Console

    from flagtown.cli import _run_table

    rows = [
        said("ok", cart=15, variant="a_la_carte", reason_tags=["fits_budget"]),
        said("ok", cart=30, variant="combo_first", reason_tags=["easy_choice"]),
        said("no", variant="combo_first", reason_tags=["no_time"]),
    ]
    run = SimpleNamespace(
        run_id="run_20261127-2300_dev_test",
        environment="development",
        mode="live",
        status="running",
        population_size=3,
        stats=lambda: compute_stats(rows),
    )
    console = Console(record=True, width=120)
    console.print(_run_table(run, blind=True))
    blind = console.export_text()
    assert "both (pooled)" in blind and "a_la_carte" not in blind and "combo_first" not in blind
    assert "A la carte" not in blind and "Combo first" not in blind  # plain names too (D-036)
    console.print(_run_table(run, blind=False))
    assert "Combo first" in console.export_text()  # shown by its plain name (D-036)
