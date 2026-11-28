"""Gate 4 · the citizen prompt (citizen-v3 since D-040): identical across variants, no banned words, versioned + hashed (A6)."""

from __future__ import annotations

import hashlib
import itertools
import re

import pytest

from flagtown.agents.prompt import PROMPT_PATH, PROMPT_VERSION, CitizenPrompt, persona_card
from flagtown.personas.generator import generate
from flagtown.stall.catalog import CATALOG
from flagtown.stall.scenario import KULHAD_CORNER

PEOPLE = generate(seed=42)
PROMPT = CitizenPrompt.load()
BANNED = ["a/b", "variant", "experiment", "hypothesis", "test group"]


def page(variant: str, language: str = "en", banner: str | None = None, network: str = "3g"):
    return KULHAD_CORNER.render(variant, language=language, banner_text=banner, network=network)


@pytest.mark.parametrize("person", PEOPLE[:25], ids=lambda p: p.citizen_id)
def test_prompt_is_byte_identical_for_both_variants_except_the_snapshot(person) -> None:
    a, b = page("a_la_carte"), page("combo_first")
    messages_a = PROMPT.messages(person, a)
    messages_b = PROMPT.messages(person, b)
    assert messages_a[0] == messages_b[0]  # system prompt
    without_a = messages_a[1]["content"].replace(a.snapshot, "<SNAPSHOT>")
    without_b = messages_b[1]["content"].replace(b.snapshot, "<SNAPSHOT>")
    assert without_a.encode() == without_b.encode()
    assert a.snapshot in messages_a[1]["content"] and b.snapshot in messages_b[1]["content"]


@pytest.mark.parametrize(
    ("variant", "language", "banner"),
    list(
        itertools.product(("a_la_carte", "combo_first"), ("en", "hi"), (None, "🪔 Diwali special"))
    ),
)
def test_prompt_contains_no_banned_words(variant: str, language: str, banner: str | None) -> None:
    for person in PEOPLE[:40]:
        text = " ".join(
            m["content"] for m in PROMPT.messages(person, page(variant, language, banner))
        )
        lowered = text.lower()
        for word in BANNED:
            assert word not in lowered, (word, person.citizen_id)
        assert not re.search(r"\b(ab|split) test", lowered)


def test_prompt_is_versioned_and_hashed() -> None:
    assert PROMPT_VERSION == "citizen-v3"
    assert PROMPT.version == "citizen-v3"
    assert PROMPT.sha256 == hashlib.sha256(PROMPT_PATH.read_bytes()).hexdigest()
    assert len(PROMPT.sha256) == 64


def test_system_prompt_keeps_the_brief_intent() -> None:
    system = PROMPT.system
    for phrase in (
        "role-playing one specific person",
        "Stay strictly in character",
        "don't know you are being studied",
        "Real people often leave",
        "Reply ONLY with JSON",
    ):
        assert phrase in system


def test_persona_card_uses_traits_only() -> None:
    person = next(p for p in PEOPLE if p.traits.preferred_language == "hi")
    card = persona_card(person)
    t = person.traits
    assert person.name in card and f"₹{t.budget_inr}" in card and str(t.age) in card
    assert "Hindi" in card
    for leak in (
        "segment",
        "synthetic",
        "persona",
        "budget_students",
        "slow_network",
        "hindi_readers",
        "flagsmith",
        "simulation",
    ):
        assert leak not in card.lower(), leak


def test_item_legend_lists_every_catalog_id_alphabetically() -> None:
    legend = PROMPT.item_legend("en")
    ids = [line.split(" = ")[0].strip("- ").strip() for line in legend.splitlines()]
    assert ids == sorted(item.id for item in CATALOG)


def test_prompt_rendering_is_deterministic() -> None:
    person, p = PEOPLE[3], page("combo_first", "hi", "🪔 Diwali special")
    assert PROMPT.messages(person, p) == PROMPT.messages(person, p)


def test_budget_is_in_plain_words() -> None:
    for person in PEOPLE[:40]:
        card = persona_card(person)
        expected = f"You have ₹{person.traits.budget_inr} on you and don't like spending all of it."
        assert expected in card


@pytest.mark.parametrize(
    ("level", "phrase"),
    [
        (1, "You're not really hungry"),
        (2, "You're not really hungry"),
        (3, "You could eat a little something"),
        (4, "You're hungry"),
        (5, "You're hungry"),
    ],
)
def test_hunger_is_plain_language_with_no_numbers(level: int, phrase: str) -> None:
    person = next(p for p in PEOPLE if p.traits.hunger_level == level)
    card = persona_card(person)
    assert phrase in card
    assert f"{level}/5" not in card and "level" not in card.lower()


@pytest.mark.parametrize(
    ("intent", "phrase"),
    [
        ("just_browsing", "You're just browsing, with no plan to buy anything."),
        ("maybe", "You might buy something if it catches your eye."),
        ("ready_to_buy", "You came here meaning to buy something."),
    ],
)
def test_visit_intent_is_described(intent: str, phrase: str) -> None:
    person = next(p for p in PEOPLE if p.traits.visit_intent == intent)
    assert phrase in persona_card(person)


def test_render_fingerprint_is_stable_and_covers_text_built_in_code(monkeypatch) -> None:
    """D-024: the prompt file's sha256 can't see the persona card or legend; this hash can."""
    from flagtown.agents import prompt as prompt_module

    base = prompt_module.render_fingerprint(PEOPLE, KULHAD_CORNER)
    assert base == prompt_module.render_fingerprint(PEOPLE, KULHAD_CORNER)
    assert len(base) == 64

    monkeypatch.setitem(prompt_module.SENSITIVITY, "high", "You count every paisa.")
    reworded_card = prompt_module.render_fingerprint(PEOPLE, KULHAD_CORNER)
    assert reworded_card != base
    monkeypatch.undo()

    monkeypatch.setattr(
        prompt_module.CitizenPrompt, "item_legend", lambda self, language: "- samosa = Samosa"
    )
    assert prompt_module.render_fingerprint(PEOPLE, KULHAD_CORNER) != base
    monkeypatch.undo()
    assert prompt_module.render_fingerprint(PEOPLE, KULHAD_CORNER) == base
