"""The pre-registered experiment (B3), defined once. Provisioning, the API, the doctor and the Mayor all
read it from here, and docs/EXPERIMENT.md freezes it before the official run.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from flagtown.flags.gateway import CONTROL_KEY, CONTROL_VALUE, TREATMENT_VALUE

EXPERIMENT_NAME = "Combo-first menu"
HYPOTHESIS = (
    'If Kulhad Corner\'s menu leads with a featured, one-tap "Chai + Samosa ₹30" combo instead '
    "of listing items à la carte, more visitors will add something to their cart, because one "
    "bundled decision takes less effort than combining items — especially for budget-conscious "
    "and time-pressed visitors."
)
SPLIT = "50/50"
ROLLOUT_PERCENT = 100
AUDIENCE = "everyone"


@dataclass(frozen=True)
class Variant:
    value: str  # the flag value FlagTown renders: "a_la_carte" or "combo_first"
    flagsmith_key: str  # the variation key Flagsmith records exposures under (D-012)
    role: Literal["control", "treatment"]
    description: str


VARIANTS: tuple[Variant, ...] = (
    Variant(CONTROL_VALUE, CONTROL_KEY, "control", "Chai → Snacks → Combos, each item with Add"),
    Variant(
        TREATMENT_VALUE,
        TREATMENT_VALUE,
        "treatment",
        'A "Today\'s pick ⭐" hero with the one-tap ₹30 combo, then Chai → Snacks',
    ),
)
