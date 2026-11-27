"""`flagtown provision`: create the experiment's Flagsmith setup with the Flagsmith CLI.

This follows Flagsmith's own "set up an experiment with a coding agent" guide (D-012):
- `feature create` + `feature variant add --key`: every variation needs a key, or it records
  no exposures. `control` is reserved for the flag's own value.
- `segment create --rules`, and `flag update --segment` for the Hindi override.
- `flagsmith api` for the metric (`experiment-metrics/`), the experiment (`experiments/`) and
  its `start/`.

It's idempotent: it reads the current state first and runs only what's missing, echoing every
exact command. `dry_run` echoes without running.

Features and segments are project-wide, so they also appear (with these defaults) in the other
environments. The override, the metric and the experiment belong to one environment.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from flagtown.config import FlagsmithEnv, Settings
from flagtown.core.errors import FlagTownError
from flagtown.flags import sdk_gateway
from flagtown.flags.admin import AdminApi
from flagtown.flags.cli_runner import run_cli
from flagtown.flags.gateway import CONTROL_VALUE, DEFAULT_BANNER_TEXT, TREATMENT_VALUE

EXPERIMENT_NAME = "Combo-first menu"
HYPOTHESIS = (
    'If Kulhad Corner\'s menu leads with a featured, one-tap "Chai + Samosa ₹30" combo instead '
    "of listing items à la carte, more visitors will add something to their cart, because one "
    "bundled decision takes less effort than combining items — especially for budget-conscious "
    "and time-pressed visitors."
)
SEGMENT_RULES: dict[str, dict[str, Any]] = {
    "budget_students": {
        "type": "ALL",
        "rules": [
            {
                "type": "ALL",
                "conditions": [
                    {"property": "occupation", "operator": "EQUAL", "value": "student"},
                    {"property": "budget_inr", "operator": "LESS_THAN_INCLUSIVE", "value": "40"},
                ],
            }
        ],
    },
    "slow_network": {
        "type": "ALL",
        "rules": [
            {
                "type": "ANY",
                "conditions": [
                    {"property": "network", "operator": "IN", "value": ["2g", "3g"]},
                ],
            }
        ],
    },
    "hindi_readers": {
        "type": "ALL",
        "rules": [
            {
                "type": "ALL",
                "conditions": [
                    {"property": "preferred_language", "operator": "EQUAL", "value": "hi"},
                ],
            }
        ],
    },
}
SEGMENT_DESCRIPTIONS = {
    "budget_students": "Students with a budget of ₹40 or less (analysis segment)",
    "slow_network": "Visitors on 2G or 3G (analysis segment)",
    "hindi_readers": "Visitors who prefer Hindi; gets the stall_menu_language = hi override",
}


class ProvisionError(FlagTownError):
    code = "provision_failed"


@dataclass(frozen=True)
class Step:
    description: str
    command: str
    ran: bool
    output: str = ""


def provision(
    settings: Settings,
    env: FlagsmithEnv,
    *,
    dry_run: bool,
    echo: Callable[[str], None] = print,
) -> list[Step]:
    steps: list[Step] = []
    api = AdminApi(settings)
    try:
        env_key = api.environment_key(env)
        if env_key is None:
            raise ProvisionError(f"No environment named {env.capitalize()} in the project (MT-03).")

        def run(
            description: str, args: list[str], *, stdin: str | None = None, env_scoped: bool = False
        ) -> dict[str, Any] | None:
            command = "flagsmith " + " ".join(_quote(a) for a in args)
            echo(f"• {description}\n  $ {command}" + (f" <<< {stdin}" if stdin else ""))
            if dry_run:
                steps.append(Step(description, command, ran=False))
                return None
            result = run_cli(
                args, settings, environment_key=env_key if env_scoped else None, stdin=stdin
            )
            steps.append(Step(description, command, ran=True, output=result.stdout[-400:]))
            if not result.ok:
                raise ProvisionError(
                    f"`{command}` failed: {(result.stderr or result.stdout).strip()[:600]}"
                )
            try:
                return (
                    json.loads(result.stdout)
                    if result.stdout.strip().startswith(("{", "["))
                    else None
                )
            except json.JSONDecodeError:
                return None

        # 1. Features (project-wide) and the keyed variation.
        features = {f.get("name"): f for f in api.features()}
        layout_name = settings.flagsmith_experiment_flag
        if layout_name not in features:
            run(
                f"create {layout_name} (control value {CONTROL_VALUE}, on)",
                [
                    "feature",
                    "create",
                    layout_name,
                    "--value",
                    CONTROL_VALUE,
                    "--enabled",
                    "--description",
                    "Kulhad Corner menu layout (experiment: Combo-first menu)",
                ],
            )
        layout = (
            {f.get("name"): f for f in api.features()}.get(layout_name) if not dry_run else None
        )
        options = (layout or features.get(layout_name) or {}).get("multivariate_options") or []
        if not any(o.get("key") == TREATMENT_VALUE for o in options):
            run(
                f"add the {TREATMENT_VALUE} variation, keyed (weight 0 outside the experiment)",
                [
                    "feature",
                    "variant",
                    "add",
                    layout_name,
                    "--value",
                    TREATMENT_VALUE,
                    "--key",
                    TREATMENT_VALUE,
                    "--weight",
                    "0",
                ],
            )
        if settings.flagsmith_festival_flag not in features:
            run(
                f"create {settings.flagsmith_festival_flag} (off)",
                [
                    "feature",
                    "create",
                    settings.flagsmith_festival_flag,
                    "--value",
                    DEFAULT_BANNER_TEXT,
                    "--description",
                    "Festival banner on the stall menu (live-flip demo, Development only)",
                ],
            )
        if settings.flagsmith_language_flag not in features:
            run(
                f"create {settings.flagsmith_language_flag} (default en)",
                [
                    "feature",
                    "create",
                    settings.flagsmith_language_flag,
                    "--value",
                    "en",
                    "--enabled",
                    "--description",
                    "Menu language: en by default, hi for hindi_readers (same in both variants)",
                ],
            )

        # 2. Segments (project-wide).
        existing = {s.get("name") for s in api.segments()}
        for name, rules in SEGMENT_RULES.items():
            if name not in existing:
                run(
                    f"create segment {name}",
                    [
                        "segment",
                        "create",
                        name,
                        "--rules",
                        json.dumps(rules, separators=(",", ":")),
                        "--description",
                        SEGMENT_DESCRIPTIONS[name],
                    ],
                )

        # 3. The Hindi override, in this environment only.
        has_override = False
        if not dry_run:
            (hi,) = sdk_gateway.probe_menu_language(
                env, settings, [("ft-provision-probe", {"preferred_language": "hi"})]
            )
            has_override = hi == "hi"
        if not has_override:
            run(
                f"override {settings.flagsmith_language_flag} = hi for hindi_readers in {env}",
                [
                    "flag",
                    "update",
                    settings.flagsmith_language_flag,
                    "--segment",
                    "hindi_readers",
                    "--value",
                    "hi",
                    "--enable",
                    "--yes",  # the CLI asks before changing a flag; this is that answer
                ],
                env_scoped=True,
            )

        # 4. The metric, in this environment.
        event = settings.flagsmith_metric_event
        metric = next(
            (m for m in api.metrics(env_key) if (m.get("definition") or {}).get("event") == event),
            None,
        )
        if metric is None:
            body = {
                "name": "Add to cart",
                "aggregation": "occurrence",
                "direction": "up",
                "definition": {"version": 1, "event": event},
            }
            created = run(
                f"create metric for event {event} (occurrence, higher is better)",
                [
                    "api",
                    f"api/v1/environments/{env_key}/experiment-metrics/",
                    "-X",
                    "POST",
                    "--input",
                    "-",
                ],
                stdin=json.dumps(body),
            )
            metric = created or {"id": "<metric id>"}

        # 5. The experiment, in this environment, then start it.
        experiment = next(
            (e for e in api.experiments(env_key) if e.get("name") == EXPERIMENT_NAME), None
        )
        if experiment is None:
            layout = {f.get("name"): f for f in api.features()}.get(layout_name) or {}
            option = next(
                (
                    o
                    for o in layout.get("multivariate_options") or []
                    if o.get("key") == TREATMENT_VALUE
                ),
                {},
            )
            body = {
                "feature": layout.get("id", "<feature id>"),
                "name": EXPERIMENT_NAME,
                "hypothesis": HYPOTHESIS,
                "metrics": [{"metric": metric.get("id"), "expected_direction": "increase"}],
                "experiment_rollout": {
                    "enabled": True,
                    "rollout_percentage": 100,
                    "feature_state_value": {"type": "string", "value": CONTROL_VALUE},
                    "multivariate_feature_state_values": [
                        {
                            "multivariate_feature_option": option.get("id", "<variation id>"),
                            "percentage_allocation": 50,
                        }
                    ],
                },
            }
            experiment = run(
                f"create experiment {EXPERIMENT_NAME} (100% rollout, 50/50)",
                [
                    "api",
                    f"api/v1/environments/{env_key}/experiments/",
                    "-X",
                    "POST",
                    "--input",
                    "-",
                ],
                stdin=json.dumps(body, ensure_ascii=False),
            )
            experiment = experiment or {"id": "<experiment id>", "status": "draft"}
        if experiment.get("status") != "running":
            run(
                f"start experiment {EXPERIMENT_NAME}",
                [
                    "api",
                    f"api/v1/environments/{env_key}/experiments/{experiment.get('id')}/start/",
                    "-X",
                    "POST",
                ],
            )
        if not steps:
            echo("Nothing to do: everything already exists.")
        return steps
    finally:
        api.close()


def _quote(arg: str) -> str:
    import shlex

    return shlex.quote(arg)
