"""Mayor proposals (B15.3–4): suggested actions as exact commands that wait for a human.

The proposals are built **in code from the facts**. The LLM never writes a command. Each command
is an argv list, and `display` is `shlex.join(argv)`, so what the human approves is exactly
what runs. Credentials travel in environment variables and never appear in a command.

Kinds:
- `toggle_flag`: the festival banner in Development (B8 keeps that flag Development-only).
- `create_followup_flag`: the multivariate flag `stall_menu_layout_v2`. Each of its 2–3
  variants answers one of the top reasons citizens gave for leaving. Every variant is at
  weight 0, the flag is off by default, and it never starts an experiment. Flagsmith features
  are project-wide, so it's labelled "project (all environments, created off)", is medium
  risk, and needs "production" typed to approve (D-029).
- `set_winner_value`: Production only, and only when Flagsmith's official result names a
  winner. It sets the winner's weight (100 or 0) once the experiment has ended (MT-14), because
  the flag is locked while the experiment runs.

The states run `pending → approved | rejected → executed | failed`, and no other move is legal.
"""

from __future__ import annotations

import json
import re
import shlex
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from flagtown.core.errors import FlagTownError
from flagtown.scenarios import DEFAULT_SCENARIO, FollowupSpec, get_scenario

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

# The official scenario's follow-up (its pack holds the ideas). Leave reason → (variant key, idea).
# No digits in the ideas: they end up in the memo, whose numbers must all come from the facts.
_DEFAULT_FOLLOWUP: FollowupSpec | None = get_scenario(DEFAULT_SCENARIO).spec.followup
FOLLOWUP_IDEAS: dict[str, tuple[str, str]] = (
    {tag: (i.key, i.idea) for tag, i in _DEFAULT_FOLLOWUP.ideas.items()}
    if _DEFAULT_FOLLOWUP
    else {}
)
FOLLOWUP_FLAG = _DEFAULT_FOLLOWUP.flag if _DEFAULT_FOLLOWUP else "followup"
PROJECT_WIDE = "project (all environments, created off)"
PROJECT_WIDE_KINDS = frozenset({"create_followup_flag"})  # Flagsmith features exist everywhere


def needs_production_confirmation(kind: str, environment: str) -> bool:
    """Production changes, and project-wide ones (which reach Production too), need
    "production" typed to approve them (A5, B15.4)."""
    return environment == "production" or kind in PROJECT_WIDE_KINDS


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

    def signature(self) -> str:
        return change_signature(self.kind, self.environment, [c.argv for c in self.commands])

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


def _words(key: str) -> str:
    return re.sub(r"[_\s]+", " ", key).strip()


def _name(key: str) -> str:
    text = _words(key)
    return text[:1].upper() + text[1:]


def change_signature(kind: str, environment: str, argvs: list[list[str]]) -> str:
    """What a proposal changes, so the same change isn't proposed twice.

    A project-wide flag is created once, whatever its description says, so its signature is the
    flag it creates. Anything else is the same change when its commands are identical.
    """
    if kind in PROJECT_WIDE_KINDS:
        return json.dumps([kind, argvs[0][:4] if argvs else []])
    return json.dumps([kind, environment, argvs])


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
            "(the reason citizens tag as curious banner) without touching either menu."
        )
    else:
        rationale = (
            f"The festival banner was on during this run, and citizens gave curious banner as a "
            f"reason {curious} times. Turning it off puts Development back to the baseline."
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


def _followup(
    facts: dict[str, Any], project_id: Any, followup: FollowupSpec | None
) -> ProposalDraft | None:
    if followup is None:
        return None
    ideas = {tag: (i.key, i.idea) for tag, i in followup.ideas.items()}
    counts: Counter[str] = Counter()
    for rows in facts["local"]["leave_reasons"].values():
        for row in rows:
            counts[row["tag"]] += row["count"]
    ranked = [(tag, n) for tag, n in counts.most_common() if tag in ideas][:3]
    if len(ranked) < 2:
        return None  # B15: 2–3 variants, so too few leave reasons means no proposal
    name = followup.flag
    keys = [ideas[tag][0] for tag, _ in ranked]
    commands = [
        Command(
            _cli(
                "feature",
                "create",
                name,
                "--value",
                "current_menu",
                "--description",
                f"Follow-up to {facts['experiment']['name']}. Each variant answers a top reason "
                "citizens gave for leaving: "
                + ", ".join(f"{key} for {tag}" for key, (tag, _) in zip(keys, ranked, strict=True))
                + ". Off everywhere, every variant at weight 0, no experiment started.",
                project_id=project_id,
            )
        )
    ]
    for key in keys:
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
    links = " ".join(
        f"`{ideas[tag][0]}` answers {_words(tag)} ({n} citizens left giving it): {ideas[tag][1]}."
        for tag, n in ranked
    )
    return ProposalDraft(
        kind="create_followup_flag",
        title="Create a follow-up flag for the next test (off everywhere, no experiment)",
        rationale=(
            f"A new flag, `{name}`, with one variant per top reason for leaving. {links} "
            f"Flagsmith features are project-wide, so `{name}` will exist in every "
            "environment, Production included, switched off there too. That's why approving it "
            'needs "production" typed. Every variant starts at weight 0 and the flag starts '
            "off, so nobody sees any of them until someone sets up a new experiment."
        ),
        environment=PROJECT_WIDE,
        risk="medium",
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
        f"gives {_name(treatment)} a {p}% probability of being best"
        if p is not None
        else f"names {_name(winner)} as the winner"
    )
    return ProposalDraft(
        kind="set_winner_value",
        title=f"Roll out {_name(winner)} to everyone in Production",
        rationale=(
            f"Flagsmith's official result {evidence}. The flag is locked while the experiment "
            f"runs, so first end the experiment in the dashboard (MT-14). Then this sets "
            f"{_name(treatment)}'s weight to {weight}%, so every visitor gets {_name(winner)}."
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
    experiment_flag: str | None = None,
    project_id: Any = None,
    followup: FollowupSpec | None = _DEFAULT_FOLLOWUP,
) -> list[ProposalDraft]:
    """The proposals for one run's facts. Flag and follow-up ideas come from its scenario."""
    drafts: list[ProposalDraft] = []
    flag = experiment_flag or facts["experiment"]["flag"]
    winner = _set_winner(facts, env_key, flag)
    if winner is not None:
        drafts.append(winner)
    followup = _followup(facts, project_id, followup)
    if followup is not None:
        drafts.append(followup)
    if facts["run"]["environment"] == "development":
        toggle = _toggle(facts, env_key, festival_flag)
        if toggle is not None:
            drafts.append(toggle)
    return drafts
