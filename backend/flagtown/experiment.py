"""The pre-registered experiment (B3), read from the default scenario pack (D-030).

Provisioning, the API, the doctor and the Mayor read it from here, and docs/EXPERIMENT.md
freezes it before the official run. Other scenarios carry their own experiment in their pack
(`get_scenario(key).experiment`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from flagtown.scenarios import DEFAULT_SCENARIO, ScenarioPack, get_scenario


@dataclass(frozen=True)
class Variant:
    value: str  # the flag value FlagTown renders
    flagsmith_key: str  # the variation key Flagsmith records exposures under (D-012)
    role: Literal["control", "treatment"]
    description: str


def variants_of(pack: ScenarioPack) -> tuple[Variant, ...]:
    return tuple(
        Variant(v.value, v.flagsmith_key, v.role, v.description) for v in pack.experiment.variants
    )


_DEFAULT = get_scenario(DEFAULT_SCENARIO)
EXPERIMENT_NAME = _DEFAULT.experiment.name
HYPOTHESIS = _DEFAULT.experiment.hypothesis
SPLIT = _DEFAULT.experiment.split
ROLLOUT_PERCENT = _DEFAULT.experiment.rollout_percent
AUDIENCE = _DEFAULT.experiment.audience
VARIANTS: tuple[Variant, ...] = variants_of(_DEFAULT)
