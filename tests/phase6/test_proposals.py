"""Gate 6 · proposals: built in code from the facts, exact commands, and a strict state machine."""

from __future__ import annotations

import itertools
import json

import pytest
from support.mayor import dev_facts

from flagtown.mayor.proposals import (
    STATUSES,
    TRANSITIONS,
    ProposalConflict,
    build_proposals,
    check_transition,
)
from flagtown.mayor.results import FlagsmithResultIn
from flagtown.store.models import FlagsmithResultRow


def test_only_the_four_legal_transitions_are_allowed() -> None:
    assert {
        ("pending", "approved"),
        ("pending", "rejected"),
        ("approved", "executed"),
        ("approved", "failed"),
    } == TRANSITIONS
    for current, new in itertools.product(STATUSES, STATUSES):
        if (current, new) in TRANSITIONS:
            check_transition(current, new)
        else:
            with pytest.raises(ProposalConflict):
                check_transition(current, new)


def key(env: str) -> str:
    return f"KEY{env.upper()}"


def test_a_development_run_gets_a_followup_and_a_toggle() -> None:
    facts = dev_facts()
    drafts = build_proposals(facts, env_key=key, project_id=56798)
    assert [d.kind for d in drafts] == ["create_followup_flag", "toggle_flag"]
    toggle = drafts[1]
    assert toggle.environment == "development" and toggle.risk == "low" and toggle.reversible
    assert [c.display for c in toggle.commands] == [
        "flagsmith flag update stall_festival_banner --enable --yes --environment KEYDEVELOPMENT"
    ]
    assert toggle.commands[0].fallback == {
        "action": "set_enabled",
        "environment": "development",
        "feature": "stall_festival_banner",
        "enabled": True,
    }
    for draft in drafts:  # nothing starts an experiment, and the follow-up flag starts off
        for command in draft.commands:
            assert command.argv[1] in ("feature", "flag"), command.display
            assert not any("experiments" in arg or arg == "start" for arg in command.argv)
            assert "--enabled" not in command.argv
    weights = [
        c.argv[c.argv.index("--weight") + 1] for c in drafts[0].commands if "--weight" in c.argv
    ]
    assert weights and set(weights) == {"0"}  # every follow-up variant gets no traffic


def with_leave_reasons(facts: dict, counts: dict[str, int]) -> dict:
    facts = json.loads(json.dumps(facts))
    facts["local"]["leave_reasons"] = {
        "a_la_carte": [{"tag": t, "count": n} for t, n in counts.items()],
        "combo_first": [],
    }
    return facts


def test_followup_variants_come_from_the_top_leave_reasons() -> None:
    facts = with_leave_reasons(
        dev_facts(), {"other": 9, "over_budget": 5, "slow_page": 3, "felt_pushy": 2, "no_time": 1}
    )
    followup = build_proposals(facts, env_key=key, project_id=56798)[0]
    assert followup.kind == "create_followup_flag"
    displays = [c.display for c in followup.commands]
    assert displays[0].startswith("flagsmith feature create stall_menu_layout_v2 ")
    assert displays[1:] == [
        f"flagsmith feature variant add stall_menu_layout_v2 --key {k} --value {k} "
        "--weight 0 --project 56798"
        for k in ("budget_pick", "lite_menu", "soft_highlight")
    ]
    # each variant is tied to the leave reason it answers, with that reason's count
    for key_, tag, n in (
        ("budget_pick", "over_budget", 5),
        ("lite_menu", "slow_page", 3),
        ("soft_highlight", "felt_pushy", 2),
    ):
        words = tag.replace("_", " ")  # plain words, no keys (D-036, D-041)
        assert f"(for people who said {words}: {n} left giving it)" in followup.rationale
        assert key_ not in followup.rationale
        assert f"{key_} for {tag}" in displays[0]  # and in the flag's own description


def test_the_followup_flag_is_project_wide_medium_risk_and_needs_production_typed() -> None:
    from flagtown.mayor.proposals import PROJECT_WIDE, needs_production_confirmation

    followup = next(
        d for d in build_proposals(dev_facts(), env_key=key) if d.kind == "create_followup_flag"
    )
    assert followup.environment == PROJECT_WIDE == "project (all environments, created off)"
    assert followup.risk == "medium"
    assert "Production included" in followup.rationale
    assert needs_production_confirmation(followup.kind, followup.environment)
    assert needs_production_confirmation("set_winner_value", "production")
    assert not needs_production_confirmation("toggle_flag", "development")


def test_no_followup_with_fewer_than_two_known_leave_reasons() -> None:
    facts = with_leave_reasons(dev_facts(), {"over_budget": 4, "other": 7})
    assert [d.kind for d in build_proposals(facts, env_key=key)] == ["toggle_flag"]


def test_the_toggle_turns_the_banner_off_when_it_ended_on() -> None:
    world = {
        "initial": {"festival_banner": {"enabled": False, "text": "x"}},
        "changes": [{"festival_banner": {"enabled": True, "text": "x"}}],
    }
    toggle = build_proposals(dev_facts(world=world), env_key=key)[-1]
    assert toggle.title == "Turn the festival banner off in Development"
    assert (
        "--disable" in toggle.commands[0].argv and toggle.commands[0].fallback["enabled"] is False
    )


def test_without_an_environment_key_there_is_no_toggle() -> None:
    assert [d.kind for d in build_proposals(dev_facts(), env_key=lambda env: None)] == [
        "create_followup_flag"
    ]


def official(win: float | None = None, winner: str | None = None) -> FlagsmithResultRow:
    body = FlagsmithResultIn(
        variants={
            "a_la_carte": {"exposures": 200, "conversions": 90},
            "combo_first": {"exposures": 200, "conversions": 110},
        },
        win_probability={"combo_first": win} if win is not None else None,
        winner=winner,
    )
    return FlagsmithResultRow(
        run_id="x",
        source="entered_from_dashboard",
        payload_json=json.dumps(body.model_dump(mode="json")),
        recorded_at="2026-11-29T06:00:00.000000Z",
    )


@pytest.mark.parametrize(
    ("environment", "win", "expected"),
    [
        ("production", 0.97, "combo_first=100"),
        ("production", 0.03, "combo_first=0"),
        ("production", 0.60, None),
        ("development", 0.97, None),
    ],
)
def test_set_winner_only_in_production_with_an_official_winner(environment, win, expected) -> None:
    facts = dev_facts(result=official(win), environment=environment)
    drafts = build_proposals(facts, env_key=key)
    winners = [d for d in drafts if d.kind == "set_winner_value"]
    if expected is None:
        assert winners == []
        return
    (winner,) = winners
    assert winner.environment == "production" and winner.risk == "high"
    assert winner.commands[0].display == (
        f"flagsmith flag update stall_menu_layout --weight {expected} --yes --environment KEYPRODUCTION"
    )
    assert winner.commands[0].fallback is None  # no verified API equivalent: CLI only
    assert "MT-14" in winner.rationale


def test_production_without_an_official_result_has_no_set_winner() -> None:
    facts = dev_facts(environment="production")
    assert all(d.kind != "set_winner_value" for d in build_proposals(facts, env_key=key))
    assert facts["verdict"]["status"] == "awaiting_official_result"
