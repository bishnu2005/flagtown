"""Gate 6 (extra) · the Mayor's local-mirror maths: Wilson intervals and P(B beats A), checked by hand.

- Wilson 95%, x=5, n=10: centre 0.5, half-width 1.96·√(0.025 + 3.8416/400)/1.38416 = 0.263409
  → [0.2366, 0.7634].
- P(B > A) with A ~ Beta(2,1) (1 of 1) and B ~ Beta(1,1) (0 of 0): ∫ 2x(1−x) dx = 1/3.
- Identical counts → exactly 1/2.
"""

from __future__ import annotations

import pytest

from flagtown.mayor.analyze import prob_b_beats_a, wilson_interval


def test_wilson_interval_matches_hand_computation() -> None:
    low, high = wilson_interval(5, 10)
    assert low == pytest.approx(0.236593, abs=1e-5) and high == pytest.approx(0.763407, abs=1e-5)
    low, high = wilson_interval(0, 10)
    assert low == pytest.approx(0.0, abs=1e-9) and high == pytest.approx(0.277540, abs=1e-5)
    assert wilson_interval(0, 0) is None


def test_prob_b_beats_a_matches_known_values() -> None:
    assert prob_b_beats_a(1, 1, 0, 0) == pytest.approx(1 / 3, abs=1e-12)
    assert prob_b_beats_a(7, 11, 7, 11) == pytest.approx(0.5, abs=1e-12)
    assert prob_b_beats_a(0, 0, 0, 0) == pytest.approx(0.5, abs=1e-12)
    # more conversions for B, same traffic → B more likely better, and monotonic
    values = [prob_b_beats_a(10, 20, b, 20) for b in (10, 12, 14, 16)]
    assert values == sorted(values) and values[0] == pytest.approx(0.5, abs=1e-9)
    assert prob_b_beats_a(100, 200, 140, 200) > 0.99


def test_prob_b_beats_a_rejects_impossible_counts() -> None:
    with pytest.raises(ValueError):
        prob_b_beats_a(5, 4, 0, 0)
