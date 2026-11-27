"""Gate 6 · the memo's number check: every number in the memo must appear in the facts (B15.2).

The LLM writes narrative only. Any digit it adds that isn't in the facts gets the memo
rejected. It's regenerated up to 2 times, then replaced by a template-only narrative.
"""

from __future__ import annotations

import pytest
from support.mayor import dev_facts

from flagtown.mayor.memo import (
    Narrative,
    allowed_numbers,
    number_violations,
    numbers_in,
    render_memo,
    template_narrative,
    word_violations,
)

FACTS = {
    "local": {"variants": {"a": {"conversion_rate": 0.6364, "exposures": 11, "conversions": 7}}},
    "quotes": [{"final_thought": "₹30 is well under my budget."}],
    "run": {"run_id": "run_20261127-1615_dev_6tlh"},
}


def test_numbers_in_text() -> None:
    assert numbers_in("7 of 11 (63.6%), ₹30, +25.3 points, 1,200 people") == [
        "7",
        "11",
        "63.6",
        "30",
        "25.3",
        "1200",
    ]


def test_numbers_from_the_facts_pass() -> None:
    text = "7 of 11 converted (63.6%, or 64%; exactly 63.64%). One said ₹30 was fine."
    assert number_violations(text, FACTS) == []


def test_an_invented_number_is_rejected() -> None:
    assert number_violations("Conversion rose by 42% overnight.", FACTS) == ["42"]
    assert number_violations("63.7% converted.", FACTS) == ["63.7"]  # not a rounding of 0.6364


def test_ids_in_the_facts_tokenise_the_same_way() -> None:
    assert number_violations("Run run_20261127-1615_dev_6tlh is done.", FACTS) == []


def test_spelled_out_quantities_in_the_narrative_are_rejected() -> None:
    assert word_violations("Twice as many citizens left, about half of them.") == [
        "twice",
        "half",
    ]
    assert word_violations("Citizens found one bundled choice easier.") == []


def test_allowed_numbers_include_percent_renderings() -> None:
    allowed = allowed_numbers(FACTS)
    assert {"63.64", "63.6", "64", "0.6364", "7", "11", "30"} <= allowed


def test_a_template_memo_passes_its_own_check() -> None:
    facts = dev_facts()
    markdown = render_memo(facts, template_narrative(facts))
    assert number_violations(markdown, facts) == []
    for section in (
        "## Verdict",
        "## Hypothesis",
        "## Setup",
        "## Results",
        "## By segment",
        "## Why",
        "## Guardrail",
        "## Caveats",
        "## Proposed actions",
    ):
        assert section in markdown, section


def test_render_puts_the_narrative_in_its_sections() -> None:
    facts = dev_facts()
    narrative = Narrative(
        verdict="VERDICT-TEXT",
        why="WHY-TEXT",
        surprise="SURPRISE-TEXT",
        caveats="CAVEATS-TEXT",
        next_steps="NEXT-TEXT",
    )
    markdown = render_memo(facts, narrative)
    texts = ("VERDICT-TEXT", "WHY-TEXT", "SURPRISE-TEXT", "CAVEATS-TEXT", "NEXT-TEXT")
    order = [markdown.index(t) for t in texts]
    assert order == sorted(order)


@pytest.mark.parametrize("field", ["verdict", "why", "surprise", "caveats", "next_steps"])
def test_a_narrative_field_with_an_invented_number_fails_the_whole_memo(field) -> None:
    facts = dev_facts()
    good = template_narrative(facts)
    bad = Narrative(
        **{**good.__dict__, field: good.__dict__[field] + " About 987 more were expected."}
    )
    assert "987" in number_violations(render_memo(facts, bad), facts)


def test_the_narrative_check_ignores_digits_inside_ids() -> None:
    from flagtown.mayor.memo import narrative_violations

    # 1615 only appears inside the run id: fine in the template, invented in the narrative
    assert number_violations("1615 citizens came.", FACTS) == []
    assert narrative_violations("1615 citizens came.", FACTS) == ["1615"]
    assert narrative_violations("7 of 11 converted (63.6%); one said ₹30.", FACTS) == []
