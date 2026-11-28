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
from flagtown.flags.experiments import next_name, open_experiment
from flagtown.flags.gateway import DEFAULT_BANNER_TEXT
from flagtown.scenarios import ScenarioPack, get_scenario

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


def treatment_share(split: str) -> int:
    """The treatment's percentage from a "control/treatment" split, e.g. "50/50" → 50."""
    parts = split.split("/")
    if len(parts) != 2 or not all(part.strip().isdigit() for part in parts):
        raise ProvisionError(f"split must look like 50/50, got {split!r}")
    control, treatment = (int(part) for part in parts)
    if control + treatment != 100:
        raise ProvisionError(f"split {split!r} doesn't add up to 100")
    return treatment


def provision(
    settings: Settings,
    env: FlagsmithEnv,
    *,
    dry_run: bool,
    echo: Callable[[str], None] = print,
    scenario: ScenarioPack | None = None,
) -> list[Step]:
    """Create what's missing for a scenario's experiment (its pack, D-030), plus the shared world
    flags and segments."""
    pack = scenario or get_scenario(settings.scenario)
    exp = pack.experiment
    control, treatment = pack.control, pack.treatment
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
        layout_name = exp.flag
        if layout_name not in features:
            run(
                f"create {layout_name} (control value {control}, on)",
                [
                    "feature",
                    "create",
                    layout_name,
                    "--value",
                    control,
                    "--enabled",
                    "--description",
                    f"{pack.name} layout (experiment: {exp.name})",
                ],
            )
        layout = (
            {f.get("name"): f for f in api.features()}.get(layout_name) if not dry_run else None
        )
        options = (layout or features.get(layout_name) or {}).get("multivariate_options") or []
        if not any(o.get("key") == treatment for o in options):
            run(
                f"add the {treatment} variation, keyed (weight 0 outside the experiment)",
                [
                    "feature",
                    "variant",
                    "add",
                    layout_name,
                    "--value",
                    treatment,
                    "--key",
                    treatment,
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
        event = exp.metric_event
        metric = next(
            (m for m in api.metrics(env_key) if (m.get("definition") or {}).get("event") == event),
            None,
        )
        if metric is None:
            body = {
                "name": event.replace("_", " ").capitalize(),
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
        known = api.experiments(env_key)
        experiment = open_experiment(known, layout_name, exp.name)  # an ended one stays ended
        new_name = next_name(known, layout_name, exp.name)
        if experiment is None:
            layout = {f.get("name"): f for f in api.features()}.get(layout_name) or {}
            option = next(
                (o for o in layout.get("multivariate_options") or [] if o.get("key") == treatment),
                {},
            )
            body = {
                "feature": layout.get("id", "<feature id>"),
                "name": new_name,
                "hypothesis": exp.hypothesis,
                "metrics": [{"metric": metric.get("id"), "expected_direction": "increase"}],
                "experiment_rollout": {
                    "enabled": True,
                    "rollout_percentage": exp.rollout_percent,
                    "feature_state_value": {"type": "string", "value": control},
                    "multivariate_feature_state_values": [
                        {
                            "multivariate_feature_option": option.get("id", "<variation id>"),
                            "percentage_allocation": treatment_share(exp.split),
                        }
                    ],
                },
            }
            experiment = run(
                f"create experiment {new_name} ({exp.rollout_percent}% rollout, {exp.split})",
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
                f"start experiment {experiment.get('name') or new_name}",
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
