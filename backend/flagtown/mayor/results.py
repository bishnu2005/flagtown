"""The official Flagsmith result for a run (B15.1): fetched from Flagsmith, or typed in.

**Fetched** (`flagtown results fetch`, source `flagsmith_api`). Checked on 2026-11-27 against the
Development experiment (D-026):
- `GET /api/v1/environments/<client key>/experiments/<id>/results/` returns
  `{"results": {"as_of", "is_final", "payload": {"metrics": [{"metric_id", "variants": {<key>:
  {"n", "sum", "sum_squares"}}, "inference": {<key>: null | {...}}, ...}], ...}}}`.
- Variation keys are Flagsmith's: `control` is our `a_la_carte`.
- `n` is the number of exposed identities. `sum` is the occurrence count of the metric event,
  so with one add_to_cart per citizen it's the number of converted citizens.
- `inference` stays null until a variation has 50 or more identities. Its fields haven't been
  seen yet, so they're kept verbatim in `raw`, not guessed at, until Phase 7 shows them.

**Typed in** (`flagtown results record`, `POST /api/runs/{run_id}/flagsmith-result`, source
`entered_from_dashboard`): the numbers on the dashboard's Results panel.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from flagtown.config import Settings
from flagtown.core.clock import iso_now
from flagtown.core.errors import ConfigError, FlagTownError
from flagtown.flags.gateway import CONTROL_KEY, CONTROL_VALUE
from flagtown.scenarios import DEFAULT_SCENARIO, ScenarioPack, get_scenario
from flagtown.store.models import FlagsmithResultRow
from flagtown.store.repo import Repo


class VariantResultIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exposures: int = Field(ge=0)
    conversions: int = Field(ge=0)
    conversion_rate: float | None = Field(None, ge=0, le=1)
    credible_interval: tuple[float, float] | None = Field(
        None, description="[low, high] of the conversion rate, each 0–1"
    )

    @model_validator(mode="after")
    def _consistent(self) -> VariantResultIn:
        if self.conversions > self.exposures:
            raise ValueError("conversions can't exceed exposures")
        if self.credible_interval is not None:
            low, high = self.credible_interval
            if not 0 <= low <= high <= 1:
                raise ValueError("credible_interval must be [low, high] with 0 ≤ low ≤ high ≤ 1")
        return self


class FlagsmithResultIn(BaseModel):
    """The official result: typed in from the dashboard, or fetched from Flagsmith's API."""

    model_config = ConfigDict(extra="forbid")

    source: Literal["entered_from_dashboard", "flagsmith_api"] = "entered_from_dashboard"
    experiment_id: int | None = None
    variants: dict[str, VariantResultIn] = Field(min_length=1)
    win_probability: dict[str, float] | None = None
    winner: str | None = None
    entered_by: str | None = Field(None, max_length=80)
    notes: str | None = Field(None, max_length=2000)
    raw: dict[str, Any] | None = Field(None, description="Flagsmith's own payload, when fetched")

    @model_validator(mode="after")
    def _consistent(self) -> FlagsmithResultIn:
        names = set(self.variants)
        for name, p in (self.win_probability or {}).items():
            if name not in names:
                raise ValueError(f"win_probability names a variant with no numbers: {name!r}")
            if not 0 <= p <= 1:
                raise ValueError("win_probability values must be between 0 and 1")
        if self.winner is not None and self.winner not in names:
            raise ValueError(f"winner must be one of {sorted(names)}")
        return self

    def unknown_variants(self, scenario: ScenarioPack) -> list[str]:
        """Variant names the run's scenario doesn't have (each pack has its own, D-030)."""
        return sorted(set(self.variants) - set(scenario.variants))


def record_result(repo: Repo, run_id: str, body: FlagsmithResultIn) -> FlagsmithResultRow:
    return repo.add_flagsmith_result(
        FlagsmithResultRow(
            run_id=run_id,
            experiment_id=body.experiment_id,
            source=body.source,
            payload_json=json.dumps(body.model_dump(mode="json"), ensure_ascii=False),
            recorded_at=iso_now(),
        )
    )


def result_from_payload(
    experiment: dict[str, Any], data: dict[str, Any], scenario: ScenarioPack | None = None
) -> FlagsmithResultIn:
    """Map Flagsmith's results payload (shape above) onto FlagsmithResultIn."""
    control = scenario.control if scenario is not None else CONTROL_VALUE

    def _ours(flagsmith_key: str) -> str:
        return control if flagsmith_key == CONTROL_KEY else flagsmith_key

    results = data.get("results") or {}
    metrics = (results.get("payload") or {}).get("metrics") or []
    wanted = {m.get("metric") for m in experiment.get("metrics") or []}
    metric = next(
        (m for m in metrics if m.get("metric_id") in wanted), metrics[0] if metrics else None
    )
    if metric is None:
        raise FlagTownError(
            "Flagsmith has no results for this experiment yet (no metric data).",
            code="no_result",
            status_code=404,
        )
    variants: dict[str, VariantResultIn] = {}
    for key, block in (metric.get("variants") or {}).items():
        n, total = int(block.get("n") or 0), float(block.get("sum") or 0)
        if total > n:
            raise FlagTownError(
                f"Flagsmith reports {total:g} add_to_cart events for {n} identities on {key}: more "
                "than one per identity, so it isn't a conversion count. Type the dashboard numbers "
                "in with `flagtown results record` instead.",
                code="ambiguous_result",
                status_code=422,
            )
        variants[_ours(key)] = VariantResultIn(
            exposures=n, conversions=int(round(total)), conversion_rate=(total / n) if n else None
        )
    return FlagsmithResultIn(
        source="flagsmith_api",
        experiment_id=experiment.get("id"),
        variants=variants,
        raw={"results": results, "experiment_status": experiment.get("status")},
        notes="Fetched from Flagsmith's experiment results API. `inference` is kept verbatim in raw.",
    )


def fetch_result(
    settings: Settings,
    environment: str,
    scenario: ScenarioPack | None = None,
    experiment_id: int | None = None,
) -> FlagsmithResultIn:
    """Read the official result of the scenario's experiment in `environment` (Admin API).

    `experiment_id` is the experiment a run recorded (D-040). Without it: the open experiment on
    the scenario's flag, else the newest one.
    """
    from flagtown.flags.admin import AdminApi

    pack = scenario or get_scenario(DEFAULT_SCENARIO)
    name = pack.experiment.name
    from flagtown.flags.experiments import latest_experiment, open_experiment

    api = AdminApi(settings)
    try:
        key = api.environment_key(environment.capitalize())
        if not key:
            raise ConfigError(f"No Flagsmith environment named {environment.capitalize()}.")
        known = api.experiments(key)
        if experiment_id is not None:
            experiment = next((e for e in known if e.get("id") == experiment_id), None)
        else:
            flag = pack.experiment.flag
            experiment = open_experiment(known, flag, name) or latest_experiment(known, flag, name)
        if experiment is None:
            raise FlagTownError(
                f"No experiment {name!r} in {environment} (MT-10).",
                code="no_experiment",
                status_code=404,
            )
        data = api.get(f"/api/v1/environments/{key}/experiments/{experiment['id']}/results/")
        return result_from_payload(experiment, data, pack)
    finally:
        api.close()
