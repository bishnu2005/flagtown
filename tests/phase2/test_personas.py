"""Gate 2 · the 400 citizens (B9): deterministic, on-target, age-consistent, names independent."""

from __future__ import annotations

import hashlib
import math
import statistics
from pathlib import Path

import pytest

from flagtown.personas.generator import ALL_TARGETS, generate, write_personas
from flagtown.personas.names import FIRST_NAMES, SURNAMES
from flagtown.personas.schema import Persona

REPO_ROOT = Path(__file__).resolve().parents[2]
COMMITTED = REPO_ROOT / "data" / "personas.v2.json"
PEOPLE = generate(seed=42)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def chi_square_p(table: list[list[int]]) -> float:
    """p-value of Pearson's chi-square independence test (stdlib only)."""
    rows, cols = len(table), len(table[0])
    total = sum(map(sum, table))
    row_sums = [sum(r) for r in table]
    col_sums = [sum(table[i][j] for i in range(rows)) for j in range(cols)]
    stat = sum(
        (table[i][j] - row_sums[i] * col_sums[j] / total) ** 2 / (row_sums[i] * col_sums[j] / total)
        for i in range(rows)
        for j in range(cols)
    )
    dof = (rows - 1) * (cols - 1)
    # Regularised upper incomplete gamma Q(dof/2, stat/2), series / continued fraction.
    a, x = dof / 2, stat / 2
    if x <= 0:
        return 1.0  # a statistic of 0 means perfect independence
    if x < a + 1:
        term = total_sum = 1 / a
        n = a
        for _ in range(500):
            n += 1
            term *= x / n
            total_sum += term
        return 1 - total_sum * math.exp(-x + a * math.log(x) - math.lgamma(a))
    b, c, d = x + 1 - a, 1e300, 1 / (x + 1 - a)
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = 1 / (an * d + b)
        c = b + an / c
        h *= d * c
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def test_generating_twice_gives_identical_files_matching_the_committed_one(tmp_path) -> None:
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    write_personas(first, seed=42)
    write_personas(second, seed=42)
    assert sha(first) == sha(second) == sha(COMMITTED)


def test_there_are_400_valid_citizens_with_unique_ids() -> None:
    assert len(PEOPLE) == 400
    assert len({p.citizen_id for p in PEOPLE}) == 400
    assert PEOPLE[41].citizen_id == "c0042"
    for person in PEOPLE:
        Persona.model_validate(person.model_dump())
        assert person.traits.population == "synthetic"
        assert person.traits.persona_version == "v2"


@pytest.mark.parametrize(
    ("trait", "value"), [(t, v) for t, shares in ALL_TARGETS.items() for v in shares]
)
def test_trait_distributions_are_within_5_points_of_target(trait: str, value: str) -> None:
    share = sum(1 for p in PEOPLE if str(getattr(p.traits, trait)) == value) / len(PEOPLE)
    assert abs(share - ALL_TARGETS[trait][value]) <= 0.05, (trait, value, share)


def test_visit_intent_has_the_v2_weights_and_is_independent_of_other_traits() -> None:
    counts = {
        v: sum(p.traits.visit_intent == v for p in PEOPLE) for v in ALL_TARGETS["visit_intent"]
    }
    assert counts == {"just_browsing": 140, "maybe": 160, "ready_to_buy": 100}  # 35/40/25 of 400
    intents = list(ALL_TARGETS["visit_intent"])
    for trait in ("occupation", "hunger_level", "time_pressure"):
        values = sorted({str(getattr(p.traits, trait)) for p in PEOPLE})
        table = [
            [
                sum(
                    p.traits.visit_intent == i and str(getattr(p.traits, trait)) == v
                    for p in PEOPLE
                )
                for i in intents
            ]
            for v in values
        ]
        assert chi_square_p(table) > 0.01, trait


def test_hindi_is_about_30_and_coffee_about_15_percent() -> None:
    hindi = sum(p.traits.preferred_language == "hi" for p in PEOPLE) / 400
    coffee = sum(p.traits.tea_preference == "prefers_coffee" for p in PEOPLE) / 400
    assert abs(hindi - 0.30) <= 0.05 and abs(coffee - 0.15) <= 0.05


def test_ages_are_consistent_with_occupations_and_bands() -> None:
    bands = {"teen": (16, 19), "young_adult": (20, 29), "adult": (30, 54), "senior": (55, 75)}
    for p in PEOPLE:
        t = p.traits
        assert 16 <= t.age <= 75
        low, high = bands[t.age_band]
        assert low <= t.age <= high, p
        if t.occupation == "student":
            assert t.age <= 25, p
        elif t.occupation == "retiree":
            assert t.age >= 58, p
        else:
            assert t.age >= 18, p


def test_budget_is_skewed_low_and_drives_price_sensitivity() -> None:
    budgets = [p.traits.budget_inr for p in PEOPLE]
    assert min(budgets) >= 10 and max(budgets) <= 150
    assert statistics.median(budgets) < statistics.mean(budgets) < 75  # skewed low

    def high_share(group):
        return sum(p.traits.price_sensitivity == "high" for p in group) / len(group)

    poor = [p for p in PEOPLE if p.traits.budget_inr <= 40]
    rich = [p for p in PEOPLE if p.traits.budget_inr > 80]
    assert high_share(poor) > high_share(rich) + 0.3


def test_network_is_correlated_with_device() -> None:
    def slow_share(device):
        group = [p for p in PEOPLE if p.traits.device == device]
        return sum(p.traits.network in ("2g", "3g") for p in group) / len(group)

    assert slow_share("low_end_android") > slow_share("iphone") + 0.3
    assert all(p.traits.network != "2g" for p in PEOPLE if p.traits.device == "desktop")


def test_name_lists_are_big_and_have_no_duplicates() -> None:
    assert len(FIRST_NAMES) >= 150 and len(set(FIRST_NAMES)) == len(FIRST_NAMES)
    assert len(SURNAMES) >= 100 and len(set(SURNAMES)) == len(SURNAMES)


def _name_bucket(person: Persona) -> int:
    return FIRST_NAMES.index(person.name.split(" ")[0]) % 4


def test_names_are_independent_of_occupation() -> None:
    occupations = sorted({p.traits.occupation for p in PEOPLE})
    table = [
        [
            sum(1 for p in PEOPLE if _name_bucket(p) == b and p.traits.occupation == o)
            for o in occupations
        ]
        for b in range(4)
    ]
    assert chi_square_p(table) > 0.01


def test_names_are_independent_of_budget() -> None:
    def band(b: int) -> int:
        return 0 if b <= 40 else 1 if b <= 80 else 2

    table = [
        [
            sum(1 for p in PEOPLE if _name_bucket(p) == b and band(p.traits.budget_inr) == k)
            for k in range(3)
        ]
        for b in range(4)
    ]
    assert chi_square_p(table) > 0.01


def test_chi_square_helper_detects_dependence() -> None:
    assert chi_square_p([[90, 10], [10, 90]]) < 0.001  # sanity check of the helper itself
    assert chi_square_p([[50, 50], [50, 50]]) > 0.99


def test_home_tiles_are_on_the_grid_outside_the_plaza_and_unique() -> None:
    tiles = [tuple(p.home_tile) for p in PEOPLE]
    assert len(set(tiles)) == 400
    for x, y in tiles:
        assert 0 <= x < 32 and 0 <= y < 20
        assert not (13 <= x <= 18 and 7 <= y <= 12)
