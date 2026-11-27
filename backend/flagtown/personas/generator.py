"""Deterministic generator for the 400 citizens (B9), written to data/personas.v2.json.

How it stays honest and reproducible:
- **Exact quotas** for the categorical traits: shuffle a list holding exactly `share × 400`
  of each value. The population matches the targets in TARGETS by construction.
- **Correlations that make sense:** age follows occupation; the budget band comes from an
  occupation-based "affluence" rank plus noise (so students skew low); price sensitivity
  follows budget; network follows device.
- **Names from their own random stream** (`seed:names`), so a name is independent of every
  other trait.
- **Persona v2 adds `visit_intent`** (just_browsing 35% / maybe 40% / ready_to_buy 25%), drawn
  from its own stream (`seed:intent`). Every v1 trait is therefore unchanged: v2 is v1 plus
  intent, and intent is independent of everything else (D-028).
- Seeding uses `random.Random(str)`, which hashes the seed with SHA-512 and doesn't depend on
  PYTHONHASHSEED, so the same seed gives the same file in any process.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from flagtown.personas.names import FIRST_NAMES, SURNAMES
from flagtown.personas.schema import Persona, Traits

POPULATION = 400
PERSONA_VERSION = "v2"
DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "personas.v2.json"
GRID = (32, 20)
PLAZA = ((13, 18), (7, 12))  # x range, y range (inclusive)

TARGETS: dict[str, dict[str, float]] = {
    "occupation": {
        "student": 0.20,
        "software_engineer": 0.10,
        "auto_driver": 0.08,
        "shopkeeper": 0.10,
        "homemaker": 0.10,
        "nurse": 0.07,
        "teacher": 0.08,
        "office_clerk": 0.11,
        "delivery_rider": 0.08,
        "retiree": 0.08,
    },
    "preferred_language": {"en": 0.70, "hi": 0.30},
    "tea_preference": {"loves_chai": 0.55, "neutral": 0.30, "prefers_coffee": 0.15},
    "diet": {"veg": 0.45, "eggetarian": 0.15, "non_veg": 0.40},
    "device": {"low_end_android": 0.35, "mid_android": 0.35, "iphone": 0.15, "desktop": 0.15},
    "time_pressure": {"low": 0.30, "medium": 0.40, "high": 0.30},
    "decision_style": {"impulsive": 0.35, "deliberate": 0.40, "indecisive": 0.25},
    "hunger_level": {"1": 0.15, "2": 0.20, "3": 0.30, "4": 0.20, "5": 0.15},
}
VISIT_INTENT: dict[str, float] = {"just_browsing": 0.35, "maybe": 0.40, "ready_to_buy": 0.25}
ALL_TARGETS: dict[str, dict[str, float]] = {**TARGETS, "visit_intent": VISIT_INTENT}
BUDGET_BANDS = (("low", 0.40, (10, 40)), ("mid", 0.35, (41, 80)), ("high", 0.25, (81, 150)))
AGE_RANGES = {
    "student": (16, 24),
    "software_engineer": (21, 50),
    "auto_driver": (22, 60),
    "shopkeeper": (22, 70),
    "homemaker": (20, 70),
    "nurse": (21, 58),
    "teacher": (23, 60),
    "office_clerk": (20, 60),
    "delivery_rider": (18, 45),
    "retiree": (58, 75),
}
AFFLUENCE = {
    "student": 0,
    "delivery_rider": 1,
    "auto_driver": 1,
    "homemaker": 2,
    "retiree": 2,
    "office_clerk": 3,
    "shopkeeper": 3,
    "nurse": 3,
    "teacher": 3,
    "software_engineer": 5,
}
SENSITIVITY = {  # budget band -> (value, weight)
    "low": (("high", 80), ("medium", 20)),
    "mid": (("medium", 70), ("high", 15), ("low", 15)),
    "high": (("low", 70), ("medium", 30)),
}
NETWORK = {  # device -> (value, weight)
    "low_end_android": (("2g", 20), ("3g", 50), ("4g", 30)),
    "mid_android": (("3g", 20), ("4g", 60), ("wifi", 20)),
    "iphone": (("4g", 60), ("wifi", 40)),
    "desktop": (("wifi", 90), ("4g", 10)),
}


def quota(rng: random.Random, shares: dict[str, float], n: int) -> list[str]:
    values = list(shares)
    counts = [round(shares[v] * n) for v in values]
    counts[-1] += n - sum(counts)
    pool = [v for v, c in zip(values, counts, strict=True) for _ in range(c)]
    rng.shuffle(pool)
    return pool


def weighted(rng: random.Random, options: tuple[tuple[str, int], ...]) -> str:
    values, weights = zip(*options, strict=True)
    return rng.choices(values, weights=weights, k=1)[0]


def age_band(age: int) -> str:
    return (
        "teen" if age <= 19 else "young_adult" if age <= 29 else "adult" if age <= 54 else "senior"
    )


def generate(seed: int = 42, n: int = POPULATION) -> list[Persona]:
    rng = random.Random(f"{seed}:traits")
    names = random.Random(f"{seed}:names")
    tiles_rng = random.Random(f"{seed}:tiles")
    intents = quota(random.Random(f"{seed}:intent"), VISIT_INTENT, n)  # own stream (v2)

    columns = {trait: quota(rng, shares, n) for trait, shares in TARGETS.items()}
    occupations = columns["occupation"]

    # Budget bands with exact shares, ranked by occupation affluence + noise.
    order = sorted(range(n), key=lambda i: AFFLUENCE[occupations[i]] + rng.gauss(0, 1.2))
    band_of: dict[int, tuple[str, tuple[int, int]]] = {}
    start = 0
    for name, share, bounds in BUDGET_BANDS:
        size = round(share * n) if name != BUDGET_BANDS[-1][0] else n - start
        for i in order[start : start + size]:
            band_of[i] = (name, bounds)
        start += size

    free_tiles = [
        (x, y)
        for x in range(GRID[0])
        for y in range(GRID[1])
        if not (PLAZA[0][0] <= x <= PLAZA[0][1] and PLAZA[1][0] <= y <= PLAZA[1][1])
    ]
    tiles = tiles_rng.sample(free_tiles, n)

    people: list[Persona] = []
    for i in range(n):
        occupation = occupations[i]
        low_age, high_age = AGE_RANGES[occupation]
        age = rng.randint(low_age, high_age)
        band, (lo, hi) = band_of[i]
        budget = lo + int((hi - lo) * rng.random() ** 1.6)  # skewed towards the low end
        device = columns["device"][i]
        traits = Traits(
            age=age,
            age_band=age_band(age),
            occupation=occupation,
            budget_inr=budget,
            price_sensitivity=weighted(rng, SENSITIVITY[band]),
            hunger_level=int(columns["hunger_level"][i]),
            time_pressure=columns["time_pressure"][i],
            decision_style=columns["decision_style"][i],
            device=device,
            network=weighted(rng, NETWORK[device]),
            preferred_language=columns["preferred_language"][i],
            diet=columns["diet"][i],
            tea_preference=columns["tea_preference"][i],
            visit_intent=intents[i],
            population="synthetic",
            persona_version=PERSONA_VERSION,
        )
        people.append(
            Persona(
                citizen_id=f"c{i + 1:04d}",
                name=f"{names.choice(FIRST_NAMES)} {names.choice(SURNAMES)}",
                avatar_seed=names.randrange(1_000_000),
                home_tile=tiles[i],
                traits=traits,
            )
        )
    return people


def to_json(people: list[Persona]) -> str:
    rows: list[dict[str, Any]] = [p.model_dump(mode="json") for p in people]
    return json.dumps(rows, ensure_ascii=False, indent=2) + "\n"


def write_personas(path: Path = DEFAULT_PATH, seed: int = 42) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_json(generate(seed)), encoding="utf-8")
    return path


def load_personas(path: Path = DEFAULT_PATH) -> list[Persona]:
    return [Persona.model_validate(row) for row in json.loads(path.read_text(encoding="utf-8"))]
