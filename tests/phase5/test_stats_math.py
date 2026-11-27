"""Gate 5 · the stats maths (B14), checked against numbers worked out by hand.

The ten-citizen fixture and every expected sum are written out in tests/support/stats_fixture.py.
"""

from __future__ import annotations

from support.stats_fixture import BUDGETS, FIXTURE, A, C, block

from flagtown.sim.stats import compute_stats


def test_stats_match_hand_computed_fixture() -> None:
    stats = compute_stats(FIXTURE, budgets=BUDGETS)
    assert stats["label"] == "local mirror"
    assert stats["segment"] == "all"
    assert stats["totals"] == {
        "citizens": 10,
        "assigned": 9,
        "decided": 7,
        "conversions": 5,
        "errors": 2,
        "excluded": 1,
        "untracked_conversions": 1,
    }
    assert stats["variants"] == {A: block(4, 2, 0.5, 25.0, 1), C: block(5, 3, 0.6, 33.33, 1)}
    assert stats["segments"]["all"] == stats["variants"]
    assert stats["segments"]["budget_students"] == {
        A: block(2, 1, 0.5, 30.0, 0),  # c0001 converted (30), c0002 left
        C: block(2, 1, 0.5, 30.0, 1),  # c0005 converted (30), c0010 errored
    }
    assert stats["segments"]["slow_network"] == {
        A: block(2, 0, 0.0, None, 1),  # c0002 left, c0004 errored; c0009 was excluded
        C: block(1, 1, 1.0, 50.0, 0),  # c0006
    }
    assert stats["segments"]["hindi_readers"] == {
        A: block(1, 1, 1.0, 20.0, 0),  # c0003
        C: block(2, 2, 1.0, 35.0, 0),  # c0006 (50) + c0008 (20)
    }
    assert stats["top_reasons"] == {
        A: [
            {"tag": "fits_budget", "count": 2},
            {"tag": "easy_choice", "count": 1},
            {"tag": "over_budget", "count": 1},
            {"tag": "liked_item", "count": 1},
        ],
        C: [
            {"tag": "easy_choice", "count": 2},
            {"tag": "felt_pushy", "count": 2},
            {"tag": "good_value", "count": 1},
            {"tag": "not_hungry", "count": 1},
            {"tag": "wants_coffee", "count": 1},
        ],
    }
    assert stats["guardrail"] == {"felt_pushy_rate": {A: 0.0, C: 0.5}}
    assert stats["quality"] == {
        "over_budget_carts": {A: 1, C: 1},
        "budget_repairs": {A: 0, C: 0},  # the fixture has no repairs (D-028)
        "over_budget_errors": {A: 0, C: 0},  # c0004 and c0010 are "decide" errors
    }


def test_segment_filter_matches_hand_computed() -> None:
    """slow_network only: c0002 (A, left), c0004 (A, error), c0006 (C, ₹50), c0009 (excluded)."""
    stats = compute_stats(FIXTURE, segment="slow_network", budgets=BUDGETS)
    assert stats["segment"] == "slow_network"
    assert stats["totals"] == {
        "citizens": 4,
        "assigned": 3,
        "decided": 2,
        "conversions": 1,
        "errors": 1,
        "excluded": 1,
        "untracked_conversions": 0,
    }
    assert stats["variants"] == {A: block(2, 0, 0.0, None, 1), C: block(1, 1, 1.0, 50.0, 0)}
    assert stats["segments"]["hindi_readers"] == {
        A: block(0, 0, None, None, 0),
        C: block(1, 1, 1.0, 50.0, 0),
    }
    assert stats["top_reasons"] == {
        A: [{"tag": "over_budget", "count": 1}],
        C: [{"tag": "easy_choice", "count": 1}, {"tag": "felt_pushy", "count": 1}],
    }
    assert stats["guardrail"] == {"felt_pushy_rate": {A: 0.0, C: 1.0}}
    assert stats["quality"] == {
        "over_budget_carts": {A: 0, C: 1},
        "budget_repairs": {A: 0, C: 0},
        "over_budget_errors": {A: 0, C: 0},
    }


def test_empty_run_has_no_rates() -> None:
    stats = compute_stats([], budgets={})
    assert stats["variants"] == {A: block(0, 0, None, None, 0), C: block(0, 0, None, None, 0)}
    assert stats["guardrail"] == {"felt_pushy_rate": {A: None, C: None}}
    assert stats["quality"] == {
        "over_budget_carts": {A: 0, C: 0},
        "budget_repairs": {A: 0, C: 0},
        "over_budget_errors": {A: 0, C: 0},
    }


def test_without_budgets_the_quality_count_is_unknown() -> None:
    assert compute_stats(FIXTURE)["quality"] == {
        "over_budget_carts": {A: None, C: None},
        "budget_repairs": {A: 0, C: 0},
        "over_budget_errors": {A: 0, C: 0},
    }


def test_repairs_and_over_budget_errors_are_counted_per_variant() -> None:
    """D-028, by hand: one combo_first citizen repaired then decided, one still over budget."""
    import dataclasses

    repaired = dataclasses.replace(FIXTURE[4], repairs={"json": 0, "items": 0, "budget": 1})
    errored = dataclasses.replace(
        FIXTURE[9], error_stage="over_budget", repairs={"json": 0, "items": 0, "budget": 1}
    )
    rows = [*FIXTURE[:4], repaired, *FIXTURE[5:9], errored]
    quality = compute_stats(rows, budgets=BUDGETS)["quality"]
    assert quality["budget_repairs"] == {A: 0, C: 2}  # c0005 and c0010 both got the repair
    assert quality["over_budget_errors"] == {A: 0, C: 1}  # only c0010 stayed over
