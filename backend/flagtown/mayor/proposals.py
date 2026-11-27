"""Mayor proposals (B15.3–4): suggested actions as exact commands that wait for a human.

The proposals are built **in code from the facts**. The LLM never writes a command. Each command
is an argv list, and `display` is `shlex.join(argv)`, so what the human approves is exactly
what runs. Credentials travel in environment variables and never appear in a command.

Kinds:
- `toggle_flag`: the festival banner in Development (B8 keeps that flag Development-only).
- `create_followup_flag`: a new multivariate flag. It has 2–3 variants named after the top
  reasons citizens gave for leaving, every variant at weight 0, and the flag off by default. It
  never starts an experiment.
- `set_winner_value`: Production only, and only when Flagsmith's official result names a
  winner. It sets the winner's weight (100 or 0) once the experiment has ended (MT-14), because
  the flag is locked while the experiment runs.

The states run `pending → approved | rejected → executed | failed`, and no other move is legal.
"""

from __future__ import annotations

import shlex
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from flagtown.core.errors import FlagTownError

KINDS = ("set_winner_value", "create_followup_flag", "toggle_flag")
STATUSES = ("pending", "approved", "rejected", "executed", "failed")
TRANSITIONS = frozenset(
    {
        ("pending", "approved"),
        ("pending", "rejected"),
        ("approved", "executed"),
        ("approved", "failed"),
    }
)

# Leave reason → (variant key, idea). No digits in the ideas: they end up in the memo, whose
# numbers must all come from the facts.
FOLLOWUP_IDEAS: dict[str, tuple[str, str]] = {
    "over_budget": ("budget_pick", "a cheap single item (cutting chai or a samosa) shown first"),
    "poor_value": ("price_breakdown", "the combo shown with its parts' prices beside it"),
    "too_many_choices": ("short_menu", "only the top picks first, the rest behind a See all link"),
    "unclear_menu": ("clear_labels", "a one-line description under every item"),
    "slow_page": ("lite_menu", "a text-only menu for slow connections"),
    "wants_coffee": ("coffee_combo", "a filter coffee and samosa combo at its parts' price"),
    "no_time": ("quick_reorder", "a one-tap same-again button"),
    "not_hungry": ("drinks_first", "drinks listed before snacks"),
    "felt_pushy": ("soft_highlight", "the combo kept in the list without the hero banner"),
}


class ProposalConflict(FlagTownError):
    code = "proposal_conflict"
    status_code = 409


class ProposalNotFound(FlagTownError):
    code = "proposal_not_found"
    status_code = 404


class ConfirmationRequired(FlagTownError):
    code = "confirmation_required"
    status_code = 403


class ExperimentNotEnded(FlagTownError):
    code = "experiment_not_ended"
    status_code = 403


def check_transition(current: str, new: str) -> None:
    if (current, new) not in TRANSITIONS:
        raise ProposalConflict(f"A {current} proposal can't become {new}.")


@dataclass(frozen=True)
class Command:
    argv: list[str]
    tool: str = "flagsmith-cli"
    # A verified Admin API equivalent, used when the CLI attempt fails (only for set_enabled).
    fallback: dict[str, Any] | None = None

    @property
    def display(self) -> str:
        return shlex.join(self.argv)

    def to_json(self) -> dict[str, Any]:
        return {
            "argv": self.argv,
            "tool": self.tool,
            "display": self.display,
            "fallback": self.fallback,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Command:
        return cls(list(data["argv"]), data.get("tool", "flagsmith-cli"), data.get("fallback"))


@dataclass
class ProposalDraft:
    kind: str
    title: str
    rationale: str
    environment: str
    risk: str
    reversible: bool
    commands: list[Command] = field(default_factory=list)

    def describe(self, proposal_id: str) -> dict[str, Any]:
        return {
            "id": proposal_id,
            "kind": self.kind,
            "title": self.title,
            "rationale": self.rationale,
            "environment": self.environment,
            "risk": self.risk,
            "reversible": self.reversible,
            "commands": [c.display for c in self.commands],
        }


def _cli(*args: str, project_id: Any = None, environment_key: str | None = None) -> list[str]:
    argv = ["flagsmith", *args]
    if project_id is not None:
        argv += ["--project", str(project_id)]
    if environment_key is not None:
        argv += ["--environment", environment_key]
    return argv


def _toggle(
    facts: dict[str, Any], env_key: Callable[[str], str | None], flag: str
) -> ProposalDraft | None:
    key = env_key("development")
    if key is None:  # no Admin API access to look up the key: no exact command, so no proposal
        return None
    final = facts["world"].get("final") or facts["world"].get("initial") or {}
    turn_on = not final.get("enabled", False)
    curious = facts["local"].get("curious_banner", 0)
    if turn_on:
        rationale = (
            "The festival banner was off for this whole run, so no citizen could react to it. "
            "Turning it on for the next Development run tests whether it draws visitors in "
            "(the curious_banner reason) without touching either menu."
        )
    else:
        rationale = (
            f"The festival banner was on during this run, and citizens cited curious_banner "
            f"{curious} times. Turning it off puts Development back to the baseline."
        )
    return ProposalDraft(
        kind="toggle_flag",
        title=f"Turn the festival banner {'on' if turn_on else 'off'} in Development",
        rationale=rationale,
        environment="development",
        risk="low",
        reversible=True,
        commands=[
            Command(
                _cli(
                    "flag",
                    "update",
                    flag,
                    "--enable" if turn_on else "--disable",
                    "--yes",
                    environment_key=key,
                ),
                fallback={
                    "action": "set_enabled",
                    "environment": "development",
                    "feature": flag,
                    "enabled": turn_on,
                },
            )
        ],
    )


def _followup(facts: dict[str, Any], project_id: Any) -> ProposalDraft | None:
    counts: Counter[str] = Counter()
    for rows in facts["local"]["leave_reasons"].values():
        for row in rows:
            counts[row["tag"]] += row["count"]
    ranked = [(tag, n) for tag, n in counts.most_common() if tag in FOLLOWUP_IDEAS][:3]
    if len(ranked) < 2:
        return None  # B15: 2–3 variants, so too few leave reasons means no proposal
    name = f"stall_followup_{ranked[0][0]}"
    reasons = ", ".join(f"{tag} ({n})" for tag, n in ranked)
    commands = [
        Command(
            _cli(
                "feature",
                "create",
                name,
                "--value",
                "current_menu",
                "--description",
                f"Follow-up to {facts['experiment']['name']}: ideas from the top leave reasons "
                f"({', '.join(tag for tag, _ in ranked)}). Off by default; no experiment is started.",
                project_id=project_id,
            )
        )
    ]
    for tag, _ in ranked:
        key, _idea = FOLLOWUP_IDEAS[tag]
        commands.append(
            Command(
                _cli(
                    "feature",
                    "variant",
                    "add",
                    name,
                    "--key",
                    key,
                    "--value",
                    key,
                    "--weight",
                    "0",
                    project_id=project_id,
                )
            )
        )
    ideas = "; ".join(f"{FOLLOWUP_IDEAS[tag][0]}: {FOLLOWUP_IDEAS[tag][1]}" for tag, _ in ranked)
    return ProposalDraft(
        kind="create_followup_flag",
        title=f"Create the follow-up flag {name} (off, no experiment)",
        rationale=(
            f"The most common reasons citizens left were {reasons}. Each one becomes a variant "
            f"to test next: {ideas}. Every variant starts at weight 0 and the flag starts off, "
            "so nobody sees any of them until someone sets up a new experiment."
        ),
        environment="development",
        risk="low",
        reversible=True,
        commands=commands,
    )


def _set_winner(
    facts: dict[str, Any], env_key: Callable[[str], str | None], flag: str
) -> ProposalDraft | None:
    verdict = facts["verdict"]
    if facts["run"]["environment"] != "production" or verdict.get("basis") != "flagsmith":
        return None
    winner = verdict.get("winner")
    key = env_key("production") if winner is not None else None
    if winner is None or key is None:
        return None
    treatment = facts["experiment"]["treatment"]
    weight = "100" if winner == treatment else "0"
    p = (facts.get("official") or {}).get("win_probability_pct", {}).get(treatment)
    evidence = (
        f"gives {treatment} a {p}% probability of being best"
        if p is not None
        else f"names {winner} as the winner"
    )
    return ProposalDraft(
        kind="set_winner_value",
        title=f"Roll out {winner} to everyone in Production",
        rationale=(
            f"Flagsmith's official result {evidence}. The flag is locked while the experiment "
            f"runs, so first end the experiment in the dashboard (MT-14). Then this sets "
            f"{treatment}'s weight to {weight}%, so every visitor gets {winner}."
        ),
        environment="production",
        risk="high",
        reversible=True,
        commands=[
            Command(
                _cli(
                    "flag",
                    "update",
                    flag,
                    "--weight",
                    f"{treatment}={weight}",
                    "--yes",
                    environment_key=key,
                )
            )
        ],
    )


def build_proposals(
    facts: dict[str, Any],
    *,
    env_key: Callable[[str], str | None],
    festival_flag: str = "stall_festival_banner",
    experiment_flag: str = "stall_menu_layout",
    project_id: Any = None,
) -> list[ProposalDraft]:
    drafts: list[ProposalDraft] = []
    winner = _set_winner(facts, env_key, experiment_flag)
    if winner is not None:
        drafts.append(winner)
    followup = _followup(facts, project_id)
    if followup is not None:
        drafts.append(followup)
    if facts["run"]["environment"] == "development":
        toggle = _toggle(facts, env_key, festival_flag)
        if toggle is not None:
            drafts.append(toggle)
    return drafts
