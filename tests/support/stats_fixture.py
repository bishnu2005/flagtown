"""The hand-computed stats fixture (Gate 5). The table and the sums are in the docstring below.

Ten citizens (A = a_la_carte, C = combo_first):

| id    | variant | status   | decision    | cart | budget | tags                       | segments                      |
|-------|---------|----------|-------------|------|--------|----------------------------|-------------------------------|
| c0001 | A       | decided  | add_to_cart | 30   | 25     | fits_budget, easy_choice   | budget_students               |
| c0002 | A       | decided  | leave       | 0    | 12     | over_budget                | budget_students, slow_network |
| c0003 | A       | decided  | add_to_cart | 20   | 40     | liked_item, fits_budget    | hindi_readers                 |
| c0004 | A       | error    |             |      | 50     |                            | slow_network                  |
| c0005 | C       | decided  | add_to_cart | 30   | 30     | easy_choice, good_value    | budget_students               |
| c0006 | C       | decided  | add_to_cart | 50   | 45     | easy_choice, felt_pushy    | slow_network, hindi_readers   |
| c0007 | C       | decided  | leave       | 0    | 80     | felt_pushy, not_hungry     |                               |
| c0008 | C       | decided  | add_to_cart | 20   | 60     | wants_coffee  (untracked)  | hindi_readers                 |
| c0009 | —       | excluded |             |      | 20     |                            | slow_network                  |
| c0010 | C       | error    |             |      | 35     |                            | budget_students               |

By hand:
- A: exposures 4 (c0001–c0004), conversions 2, rate 2/4 = 0.5, avg cart (30+20)/2 = 25.0, errors 1.
- C: exposures 5 (c0005–c0008, c0010), conversions 3, rate 3/5 = 0.6, avg (30+50+20)/3 = 33.33, errors 1.
- Totals: 10 citizens, 9 assigned, 7 decided, 5 conversions, 2 errors, 1 excluded, 1 untracked.
- felt_pushy among decided: A 0/3 = 0.0 · C 2/4 = 0.5.
- Carts over budget: A 1 (c0001: 30 > 25) · C 1 (c0006: 50 > 45; c0005 is exactly 30 = 30).
"""

from __future__ import annotations

from flagtown.sim.stats import Outcome

BUDGETS = {
    "c0001": 25,
    "c0002": 12,
    "c0003": 40,
    "c0004": 50,
    "c0005": 30,
    "c0006": 45,
    "c0007": 80,
    "c0008": 60,
    "c0009": 20,
    "c0010": 35,
}


def outcome(cid, variant, status, decision=None, cart=0, tags=(), segments=(), tracked=None):
    converted = status == "decided" and decision == "add_to_cart"
    return Outcome(
        citizen_id=cid,
        identifier=f"ft-dev-test-{cid}",
        status=status,
        segments=list(segments),
        variant=variant,
        decision=decision,
        items=["samosa"] if converted else [],
        cart_value_inr=cart,
        reason_tags=list(tags),
        tracked=converted if tracked is None else tracked,
        excluded_reason="not_in_running_experiment" if status == "excluded" else None,
        error_stage="decide" if status == "error" else None,
    )


A, C = "a_la_carte", "combo_first"
FIXTURE = [
    outcome("c0001", A, "decided", "add_to_cart", 30, ["fits_budget", "easy_choice"], ["budget_students"]),
    outcome("c0002", A, "decided", "leave", 0, ["over_budget"], ["budget_students", "slow_network"]),
    outcome("c0003", A, "decided", "add_to_cart", 20, ["liked_item", "fits_budget"], ["hindi_readers"]),
    outcome("c0004", A, "error", segments=["slow_network"]),
    outcome("c0005", C, "decided", "add_to_cart", 30, ["easy_choice", "good_value"], ["budget_students"]),
    outcome("c0006", C, "decided", "add_to_cart", 50, ["easy_choice", "felt_pushy"], ["slow_network", "hindi_readers"]),
    outcome("c0007", C, "decided", "leave", 0, ["felt_pushy", "not_hungry"]),
    outcome("c0008", C, "decided", "add_to_cart", 20, ["wants_coffee"], ["hindi_readers"], tracked=False),
    outcome("c0009", None, "excluded", segments=["slow_network"]),
    outcome("c0010", C, "error", segments=["budget_students"]),
]  # fmt: skip


def block(exposures, conversions, rate, avg, errors, excluded=0):
    return {
        "exposures": exposures,
        "conversions": conversions,
        "conversion_rate": rate,
        "avg_cart_value_inr": avg,
        "errors": errors,
        "excluded": excluded,
    }
