"""Generic scenarios (D-030): any A/B test is a scenario pack, and the engine runs every pack.

Two packs ship. Kulhad Corner is the official experiment; QuickRecharge (`data_recharge`) is an
unrelated page with its own flag, metric, items, tags, persona card and prompt. Every check here
runs on both, so nothing in the engine can quietly depend on the chai stall.
"""

from __future__ import annotations

import asyncio
import hashlib
import itertools
import json
import re
import shutil
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from support.api import check, check_error

from flagtown.agents.prompt import CitizenPrompt, persona_card, render_fingerprint
from flagtown.core.errors import ConfigError
from flagtown.core.events import EVENT_TYPES  # noqa: F401  (the protocol is shared by every pack)
from flagtown.flags.fake_gateway import FakeGateway
from flagtown.flags.gateway import GatewayRegistry
from flagtown.mayor.memo import number_violations
from flagtown.mayor.service import MayorService
from flagtown.personas.generator import load_personas
from flagtown.scenarios import PACKS_DIR, available, get_scenario, load_pack
from flagtown.sim.replay import load_events
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE = json.loads((REPO_ROOT / "tests" / "fixtures" / "kulhad_baseline.json").read_text())
PACKS = ["kulhad_corner", "data_recharge"]
PEOPLE = load_personas()
BANNED = ["a/b", "variant", "experiment", "hypothesis", "test group"]


def test_both_packs_ship_and_load() -> None:
    assert available() == sorted(PACKS)
    for key in PACKS:
        pack = get_scenario(key)
        assert pack.key == key and len(pack.variants) == 2 and pack.prompt_path.exists()


def test_the_kulhad_pack_reproduces_what_was_reviewed() -> None:
    """The decisions confirmed in Phase 4 stay valid: citizens see byte-identical text."""
    pack = get_scenario("kulhad_corner")
    prompt = CitizenPrompt.for_scenario(pack)
    assert (prompt.version, prompt.sha256) == (
        BASELINE["prompt_version"],
        BASELINE["prompt_sha256"],
    )
    assert render_fingerprint(PEOPLE, pack) == BASELINE["render_sha256"]
    for key, (snapshot_sha, menu_sha) in BASELINE["pages"].items():
        variant, language, banner, network = key.split("|")
        page = pack.render(
            variant,
            language=language,
            banner_text="🪔 Diwali special — free elaichi upgrade" if banner == "True" else None,
            network=network,
        )
        menu = json.dumps(page.menu, ensure_ascii=False, sort_keys=True).encode()
        assert (page.snapshot_sha256, hashlib.sha256(menu).hexdigest()) == (
            snapshot_sha,
            menu_sha,
        ), key


@pytest.mark.parametrize("key", PACKS)
def test_both_variants_show_the_same_items_at_the_same_prices(key: str) -> None:
    pack = get_scenario(key)
    for language in pack.spec.page.languages:
        shown = []
        for variant in pack.variants:
            page = pack.render(variant, language=language, banner_text=None, network="4g")
            items = [i for s in page.menu["sections"] for i in s["items"]]
            assert len(items) == len({i["id"] for i in items}), "an item is shown twice"
            shown.append(sorted((i["id"], i["price_inr"]) for i in items))
        assert shown[0] == shown[1] == sorted((i.id, i.price) for i in pack.items())


@pytest.mark.parametrize("key", PACKS)
def test_the_load_note_depends_on_the_network_only(key: str) -> None:
    pack = get_scenario(key)
    for network in ("2g", "3g", "4g", "wifi"):
        lines = {
            pack.render(v, language="en", banner_text=None, network=network).snapshot.splitlines()[
                0
            ]
            for v in pack.variants
        }
        assert lines == {pack.load_note(network)}


@pytest.mark.parametrize("key", PACKS)
def test_prompts_are_identical_across_variants_except_the_snapshot(key: str) -> None:
    pack = get_scenario(key)
    prompt = CitizenPrompt.for_scenario(pack)
    for person in PEOPLE[:20]:
        a, b = (
            pack.render(v, language="en", banner_text=None, network="3g") for v in pack.variants
        )
        ma, mb = prompt.messages(person, a), prompt.messages(person, b)
        assert ma[0] == mb[0]
        assert ma[1]["content"].replace(a.snapshot, "<S>") == mb[1]["content"].replace(
            b.snapshot, "<S>"
        )


@pytest.mark.parametrize("key", PACKS)
def test_prompts_have_no_banned_words(key: str) -> None:
    pack = get_scenario(key)
    prompt = CitizenPrompt.for_scenario(pack)
    for person, variant, language in itertools.product(PEOPLE[:15], pack.variants, ("en", "hi")):
        page = pack.render(variant, language=language, banner_text=None, network="4g")
        text = " ".join(m["content"] for m in prompt.messages(person, page)).lower()
        assert not any(word in text for word in BANNED), (key, person.citizen_id)
        assert not re.search(r"\b(ab|split) test", text)


def test_each_pack_chooses_its_persona_card() -> None:
    person = PEOPLE[0]
    kulhad = persona_card(person, get_scenario("kulhad_corner"))
    recharge = persona_card(person, get_scenario("data_recharge"))
    assert "You eat" in kulhad and "chai" in kulhad
    assert "You eat" not in recharge and "chai" not in recharge and "hungry" not in recharge.lower()
    assert f"₹{person.traits.budget_inr}" in kulhad and f"₹{person.traits.budget_inr}" in recharge


def test_the_decision_schema_uses_the_packs_own_tags() -> None:
    recharge = get_scenario("data_recharge").decision_model
    base = {
        "glance_thought": "Packs, packs.",
        "decision": "leave",
        "items": [],
        "final_thought": "I don't need data today.",
        "confidence": 0.5,
    }
    recharge.model_validate({**base, "reason_tags": ["not_needed"]})
    with pytest.raises(ValidationError):
        recharge.model_validate({**base, "reason_tags": ["wants_coffee"]})  # a chai-stall tag
    kulhad = get_scenario("kulhad_corner").decision_model
    kulhad.model_validate({**base, "reason_tags": ["wants_coffee"]})
    with pytest.raises(ValidationError):
        kulhad.model_validate({**base, "reason_tags": ["not_needed"]})


def _broken(tmp_path: Path, change) -> Path:
    root = tmp_path / "kulhad_corner"
    shutil.copytree(PACKS_DIR / "kulhad_corner", root)
    spec = yaml.safe_load((root / "scenario.yaml").read_text())
    change(spec)
    (root / "scenario.yaml").write_text(yaml.safe_dump(spec, allow_unicode=True))
    return root


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda s: s["experiment"]["variants"].reverse(), "control first"),
        (lambda s: s["experiment"]["variants"][1].update(flagsmith_key="other"), "flagsmith_key"),
        (lambda s: s["experiment"]["variants"][0].update(role="treatment"), "control first"),
        (lambda s: s["experiment"]["variants"][0]["layout"].update(sections=["chai", "desserts"]), "unknown section"),
        (lambda s: s["experiment"]["variants"][1]["layout"]["featured"].update(item="pizza"), "featured item"),
        (lambda s: s["experiment"]["variants"][1]["layout"].update(sections=["chai"]), "same items"),
        (lambda s: s.update(reason_tags=["fits_budget", "over_budget"]), "'other'"),
        (lambda s: s["followup"]["ideas"].update(made_up={"key": "x", "idea": "y"}), "unknown reason"),
        (lambda s: s["bundle"].update(item="pizza"), "bundle item"),
        (lambda s: s["items"].append(dict(s["items"][0])), "unique"),
        (lambda s: s.update(key="other_key"), "declares key"),
    ],
)  # fmt: skip
def test_malformed_or_unfair_packs_are_refused(tmp_path: Path, change, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load_pack(_broken(tmp_path, change))


def test_a_pack_without_its_prompt_is_refused(tmp_path: Path) -> None:
    root = _broken(tmp_path, lambda s: None)
    (root / "citizen_prompt.md").unlink()
    with pytest.raises(ConfigError, match="citizen_prompt.md"):
        load_pack(root)


def _manager(settings) -> tuple[RunManager, dict[str, FakeGateway]]:
    gateways: dict[str, FakeGateway] = {}

    def factory(env, _s):
        gateways.setdefault(env, FakeGateway(env))
        return gateways[env]

    manager = RunManager(
        settings,
        repo=Repo(make_engine(settings.database_url)),
        gateways=GatewayRegistry(settings, factory=factory),
        mock_gateway_factory=lambda env: gateways.setdefault(env, FakeGateway(env)),
        stats_interval_s=0.05,
        mock_latency=(0.0, 0.01),
    )
    return manager, gateways


def test_a_run_of_the_second_pack_goes_end_to_end(settings) -> None:
    manager, gateways = _manager(settings)

    async def main():
        run = await manager.start("development", 30, "mock", scenario="data_recharge")
        await manager.wait(run.run_id)
        return run

    run = asyncio.run(main())
    pack = get_scenario("data_recharge")
    assert run.status == "completed" and run.scenario is pack
    variants = {o.variant for o in run.outcomes if o.variant}
    assert variants == {"plans_list", "recommended_first"}
    fake = gateways["development"]
    assert all(c.event == "recharge" for c in fake.conversions)  # the pack's own metric event
    assert len(fake.conversions) == sum(o.converted for o in run.outcomes) > 0
    for o in run.outcomes:
        if o.converted:
            assert set(o.items) <= pack.item_ids and o.cart_value_inr == pack.cart_value(o.items)
            assert (
                o.cart_value_inr
                <= next(p for p in PEOPLE if p.citizen_id == o.citizen_id).traits.budget_inr
            )
    stats = run.stats()
    assert set(stats["variants"]) == {"plans_list", "recommended_first"}
    folder = Path(settings.runs_dir) / run.run_id
    meta = json.loads((folder / "run.json").read_text())
    assert meta["scenario"] == "data_recharge" and meta["scenario_sha256"] == pack.sha256
    assert meta["config"]["metric_event"] == "recharge"
    assert meta["config"]["experiment_flag"] == "recharge_page_layout"
    assert meta["prompt_render_sha256"] == manager.render_sha256(pack)
    assert meta["realism"]["bundle_word"] is None  # this pack has no bundle
    order = [
        "citizen.spawned",
        "citizen.assigned",
        "citizen.thinking",
        "citizen.decided",
        "citizen.left",
    ]
    by_citizen: dict[str, list[str]] = {}
    for event in load_events(folder / "events.jsonl"):
        if event["citizen_id"]:
            by_citizen.setdefault(event["citizen_id"], []).append(event["type"])
    assert all(types == order for cid, types in by_citizen.items() if "citizen.decided" in types)


def test_the_mayor_briefs_any_pack(settings) -> None:
    manager, _ = _manager(settings)

    async def main():
        run = await manager.start("development", 40, "mock", scenario="data_recharge")
        await manager.wait(run.run_id)
        mayor = MayorService(settings, manager.repo, manager, None, env_key=lambda env: "KEYDEV")
        return await mayor.brief(run.run_id, use_llm=False)

    brief = asyncio.run(main())
    facts = json.loads(brief.memo.facts_json)
    assert facts["experiment"]["name"] == "Recommended-first recharge"
    assert facts["experiment"]["scenario"] == "data_recharge" and facts["bundle"] is None
    assert number_violations(brief.memo.markdown, facts) == []
    assert "Recommended-first recharge" in brief.memo.markdown
    assert "believed the" not in brief.memo.markdown  # no bundle, so no bundle line
    followups = [p for p in brief.proposals if p.kind == "create_followup_flag"]
    assert followups and "recharge_page_layout_v2" in followups[0].commands_json
    assert all(
        "stall_" not in p.commands_json.replace("stall_festival_banner", "")
        for p in brief.proposals
    )


def test_an_unknown_scenario_is_refused(settings) -> None:
    manager, _ = _manager(settings)
    with pytest.raises(Exception, match="unknown scenario"):
        asyncio.run(manager.start("development", 3, "mock", scenario="nope"))


def test_the_api_lists_and_runs_any_pack(client) -> None:
    listed = check(client, "GET", "/api/scenarios", client.get("/api/scenarios"))
    assert [s["key"] for s in listed] == sorted(PACKS)
    recharge = next(s for s in listed if s["key"] == "data_recharge")
    assert recharge["metric_event"] == "recharge" and recharge["variants"] == [
        "plans_list",
        "recommended_first",
    ]
    config = client.get("/api/config?scenario=data_recharge").json()
    assert config["scenario"] == "data_recharge"
    assert config["experiment"]["flag"] == "recharge_page_layout"
    assert config["prompt"]["version"] == "recharge-v2"
    check_error(client.get("/api/config?scenario=nope"), 400, "bad_request")
    started = client.post(
        "/api/runs",
        json={
            "environment": "development",
            "population_size": 6,
            "mode": "mock",
            "scenario": "data_recharge",
        },
    )
    assert started.status_code == 201, started.text
    run_id = started.json()["run_id"]
    import time

    deadline = time.monotonic() + 30
    while client.get(f"/api/runs/{run_id}").json()["status"] != "completed":
        assert time.monotonic() < deadline
        time.sleep(0.05)
    stats = client.get(f"/api/runs/{run_id}/stats").json()
    assert set(stats["variants"]) == {"plans_list", "recommended_first"}
    detail = client.get(f"/api/runs/{run_id}/decisions/c0001").json()
    assert detail["menu"]["variant"] in ("plans_list", "recommended_first")
    bad = {"environment": "development", "population_size": 2, "mode": "mock", "scenario": "nope"}
    check_error(client.post("/api/runs", json=bad), 400, "bad_request")


class FakeAdmin:
    def __init__(self, settings) -> None:
        pass

    def environment_key(self, name):
        return "CLIENTKEY"

    def features(self):
        return []

    def segments(self):
        return []

    def metrics(self, key):
        return []

    def experiments(self, key):
        return []

    def close(self):
        pass


def test_provisioning_is_driven_by_the_pack(settings, monkeypatch) -> None:
    from flagtown.flags import provision as provision_module

    monkeypatch.setattr(provision_module, "AdminApi", FakeAdmin)
    steps = provision_module.provision(
        settings,
        "development",
        dry_run=True,
        echo=lambda _: None,
        scenario=get_scenario("data_recharge"),
    )
    commands = "\n".join(step.command for step in steps)
    assert "feature create recharge_page_layout --value plans_list --enabled" in commands
    assert "--key recommended_first" in commands
    assert "create metric for event recharge" in "\n".join(step.description for step in steps)
    assert "Recommended-first recharge" in "\n".join(step.description for step in steps)
    assert "stall_menu_layout" not in commands
