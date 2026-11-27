"""Gate 2 · Kulhad Corner menu (B10): fair variants, golden snapshots, deterministic text."""

from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path

import pytest

from flagtown.stall.catalog import CATALOG
from flagtown.stall.scenario import KULHAD_CORNER

REPO_ROOT = Path(__file__).resolve().parents[2]
GOLDEN = REPO_ROOT / "tests" / "golden"
BANNER = "🪔 Diwali special — free elaichi upgrade"
CASES = list(itertools.product(("a_la_carte", "combo_first"), ("en", "hi"), (False, True)))


def render(variant: str, language: str = "en", banner: bool = False, network: str = "3g"):
    return KULHAD_CORNER.render(
        variant, language=language, banner_text=BANNER if banner else None, network=network
    )


def items(menu: dict) -> dict[str, int]:
    return {i["id"]: i["price_inr"] for s in menu["sections"] for i in s["items"]}


@pytest.mark.parametrize(("variant", "language", "banner"), CASES)
def test_snapshot_matches_golden(variant: str, language: str, banner: bool) -> None:
    page = render(variant, language, banner)
    name = f"snapshot_{variant}_{language}_{'banner' if banner else 'plain'}"
    assert page.snapshot == (GOLDEN / f"{name}.txt").read_text()
    assert page.menu == json.loads((GOLDEN / f"{name}.json").read_text())
    assert page.snapshot_sha256 == hashlib.sha256(page.snapshot.encode()).hexdigest()


@pytest.mark.parametrize("language", ["en", "hi"])
def test_both_variants_have_identical_items_and_prices(language: str) -> None:
    a, b = items(render("a_la_carte", language).menu), items(render("combo_first", language).menu)
    assert a == b == {i.id: i.price_inr for i in CATALOG}


def test_combo_costs_exactly_cutting_chai_plus_samosa() -> None:
    prices = {i.id: i.price_inr for i in CATALOG}
    assert prices["combo_chai_samosa"] == prices["cutting_chai"] + prices["samosa"] == 30


def test_combo_first_leads_with_one_tap_combo_and_never_repeats_it() -> None:
    menu = render("combo_first").menu
    assert [s["id"] for s in menu["sections"]] == ["featured", "chai", "snacks"]
    featured = menu["sections"][0]["items"]
    assert [(i["id"], i["cta"], i["one_tap"]) for i in featured] == [
        ("combo_chai_samosa", "Add combo", True)
    ]
    ids = [i["id"] for s in menu["sections"] for i in s["items"]]
    assert ids.count("combo_chai_samosa") == 1


def test_a_la_carte_lists_chai_snacks_combos_with_add_buttons() -> None:
    menu = render("a_la_carte").menu
    assert [s["id"] for s in menu["sections"]] == ["chai", "snacks", "combos"]
    assert {i["cta"] for s in menu["sections"] for i in s["items"]} == {"Add"}
    assert not any(i["one_tap"] for s in menu["sections"] for i in s["items"])


@pytest.mark.parametrize("variant", ["a_la_carte", "combo_first"])
def test_nothing_preselected_and_no_pressure_tactics(variant: str) -> None:
    page = render(variant, banner=True)
    assert "selected" not in json.dumps(page.menu)
    lowered = page.snapshot.lower()
    for word in ("hurry", "only ", "left", "limited", "ends in", "timer", "discount", "% off"):
        assert word not in lowered, word


@pytest.mark.parametrize("network", ["2g", "3g", "4g", "wifi"])
def test_load_note_depends_on_network_not_on_variant(network: str) -> None:
    first = render("a_la_carte", network=network).snapshot.splitlines()[0]
    assert first == render("combo_first", network=network).snapshot.splitlines()[0]
    assert first.startswith("(The page took about")
    assert (
        first
        != render(
            "a_la_carte", network="wifi" if network != "wifi" else "2g"
        ).snapshot.splitlines()[0]
    )


def test_banner_appears_only_when_on_and_hindi_uses_hindi_names() -> None:
    assert BANNER not in render("a_la_carte").snapshot
    assert BANNER in render("a_la_carte", banner=True).snapshot
    assert "कटिंग चाय" in render("a_la_carte", "hi").snapshot
    assert "Cutting chai" not in render("a_la_carte", "hi").snapshot


def test_rendering_is_deterministic() -> None:
    assert render("combo_first", "hi", True).snapshot == render("combo_first", "hi", True).snapshot


def test_cart_value_is_computed_from_the_catalog() -> None:
    assert KULHAD_CORNER.cart_value(["cutting_chai", "samosa"]) == 30
    assert KULHAD_CORNER.cart_value(["combo_chai_samosa", "poha"]) == 60
