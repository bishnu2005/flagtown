"""Gate 6 · LIVE (needs the installed Flagsmith CLI): every flag in every proposal command exists.

For each command the Mayor can propose (toggle_flag, create_followup_flag, set_winner_value),
it runs `flagsmith <command> --help` and checks the usage takes the feature name as its
positional argument, and that every `--flag` used is in the help. The Flagsmith CLI (v2.0.0)
has no dry-run of its own, so FlagTown's `mayor execute --dry-run` shows the exact commands
instead (tested offline). D-029 records the verified syntax.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest
from support.mayor import dev_facts

from flagtown.mayor.proposals import build_proposals
from flagtown.mayor.results import FlagsmithResultIn
from flagtown.store.models import FlagsmithResultRow

pytestmark = pytest.mark.live


def all_commands() -> list[list[str]]:
    win = FlagsmithResultIn(
        variants={
            "a_la_carte": {"exposures": 200, "conversions": 80},
            "combo_first": {"exposures": 200, "conversions": 104},
        },
        win_probability={"combo_first": 0.99},
    )
    row = FlagsmithResultRow(
        run_id="x",
        source="entered_from_dashboard",
        payload_json=json.dumps(win.model_dump(mode="json")),
        recorded_at="2026-11-29T06:00:00.000000Z",
    )
    drafts = build_proposals(dev_facts(), env_key=lambda e: "KEY", project_id=56798)
    drafts += build_proposals(
        dev_facts(result=row, environment="production"), env_key=lambda e: "KEY"
    )
    assert {d.kind for d in drafts} == {"toggle_flag", "create_followup_flag", "set_winner_value"}
    return [c.argv for d in drafts for c in d.commands]


def test_every_flag_in_every_proposal_command_is_in_the_cli_help() -> None:
    if shutil.which("flagsmith") is None:
        pytest.fail("the Flagsmith CLI is not installed (MT-12): a required live check can't skip")
    checked = set()
    for argv in all_commands():
        path = argv[1:4] if argv[1:3] == ["feature", "variant"] else argv[1:3]
        helped = subprocess.run(
            ["flagsmith", *path, "--help"], capture_output=True, text=True, timeout=30, check=False
        )
        text = helped.stdout + helped.stderr
        assert helped.returncode == 0, text
        usage = f"flagsmith {' '.join(path)} <"
        assert usage in text, (path, text[:300])
        positional = argv[1 + len(path)]
        assert not positional.startswith("-"), argv  # the feature name comes first
        for flag in (token.split("=", 1)[0] for token in argv if token.startswith("--")):
            assert re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", text), (flag, path)
            checked.add((" ".join(path), flag))
    assert ("flag update", "--weight") in checked and ("feature create", "--description") in checked
    print("\nverified:", sorted(checked))
