"""Gate 6 (extra) · the Mayor's local-mirror maths, checked by hand (D-029).

95% Beta(1,1) posterior credible intervals, to match Flagsmith's Bayesian reporting:
- 0 of 0 → Beta(1,1), uniform: the interval is [0.025, 0.975].
- 1 of 1 → Beta(2,1), CDF x²: the interval is [√0.025, √0.975] = [0.158114, 0.987421].
- 0 of 1 → Beta(1,2), CDF 1 − (1 − x)²: [1 − √0.975, 1 − √0.025] = [0.012579, 0.841886].
- 5 of 10 → Beta(6,6) is symmetric, so low + high = 1. It's also cross-checked by integrating
  the density numerically.
P(B > A): A ~ Beta(2,1) and B ~ Beta(1,1) give ∫ 2x(1 − x) dx = 1/3, and identical counts give 1/2.
"""

from __future__ import annotations

import math

import pytest

from flagtown.mayor.analyze import beta_cdf, credible_interval, prob_b_beats_a


@pytest.mark.parametrize(
    ("x", "n", "low", "high"),
    [
        (0, 0, 0.025, 0.975),
        (1, 1, math.sqrt(0.025), math.sqrt(0.975)),
        (0, 1, 1 - math.sqrt(0.975), 1 - math.sqrt(0.025)),
    ],
)
def test_credible_interval_matches_closed_forms(x, n, low, high) -> None:
    got = credible_interval(x, n)
    assert got[0] == pytest.approx(low, abs=1e-9) and got[1] == pytest.approx(high, abs=1e-9)


def _integrated_cdf(x: float, a: float, b: float, steps: int = 20000) -> float:
    """∫₀ˣ Beta(a, b) density, by Simpson's rule (an independent check of beta_cdf)."""
    norm = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b))
    h = x / steps
    total = 0.0
    for i in range(steps + 1):
        t = i * h
        f = norm * t ** (a - 1) * (1 - t) ** (b - 1) if 0 < t < 1 else 0.0
        total += f * (1 if i in (0, steps) else 4 if i % 2 else 2)
    return total * h / 3


@pytest.mark.parametrize(("a", "b"), [(6, 6), (8, 4), (12, 30), (31, 11)])
def test_beta_cdf_matches_numerical_integration(a: int, b: int) -> None:
    for x in (0.1, 0.3, 0.5, 0.7, 0.9):
        assert beta_cdf(x, a, b) == pytest.approx(_integrated_cdf(x, a, b), abs=1e-8)


def test_symmetric_counts_give_a_symmetric_interval_with_95_percent_inside() -> None:
    low, high = credible_interval(5, 10)
    assert low + high == pytest.approx(1.0, abs=1e-9) and low == pytest.approx(0.2338, abs=1e-4)
    assert beta_cdf(high, 6, 6) - beta_cdf(low, 6, 6) == pytest.approx(0.95, abs=1e-9)
    with pytest.raises(ValueError):
        credible_interval(5, 4)


def test_prob_b_beats_a_matches_known_values() -> None:
    assert prob_b_beats_a(1, 1, 0, 0) == pytest.approx(1 / 3, abs=1e-12)
    assert prob_b_beats_a(7, 11, 7, 11) == pytest.approx(0.5, abs=1e-12)
    assert prob_b_beats_a(0, 0, 0, 0) == pytest.approx(0.5, abs=1e-12)
    values = [prob_b_beats_a(10, 20, b, 20) for b in (10, 12, 14, 16)]
    assert values == sorted(values) and values[0] == pytest.approx(0.5, abs=1e-9)
    assert prob_b_beats_a(100, 200, 140, 200) > 0.99


def test_prob_b_beats_a_rejects_impossible_counts() -> None:
    with pytest.raises(ValueError):
        prob_b_beats_a(5, 4, 0, 0)
