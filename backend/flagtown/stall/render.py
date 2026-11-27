"""Render Kulhad Corner for one variant (B10): menu JSON plus a deterministic text snapshot.

- `a_la_carte`: Chai → Snacks → Combos, every item with an "Add" button.
- `combo_first`: a "Today's pick ⭐" hero with the combo and a one-tap "Add combo", then Chai →
  Snacks. The combo isn't repeated.
Nothing is pre-selected. There are no timers, no scarcity lines and no discounts. The first
line is a load note that depends only on the network, never on the variant.
"""

from __future__ import annotations

import hashlib
from typing import Any

from flagtown.core.scenario import RenderedPage
from flagtown.stall.catalog import CATALOG, COMBO_ID, Item

VARIANTS = ("a_la_carte", "combo_first")
TEXT = {
    "en": {
        "title": "KULHAD CORNER · chai & snacks",
        "featured": "Today's pick ⭐",
        "chai": "Chai",
        "snacks": "Snacks",
        "combos": "Combos",
        "add": "Add",
        "add_combo": "Add combo",
    },
    "hi": {
        "title": "कुल्हड़ कॉर्नर · चाय और नाश्ता",
        "featured": "आज की पसंद ⭐",
        "chai": "चाय",
        "snacks": "नाश्ता",
        "combos": "कॉम्बो",
        "add": "जोड़ें",
        "add_combo": "कॉम्बो जोड़ें",
    },
}
LOAD = {
    "2g": ("about 12 seconds", "2G"),
    "3g": ("about 6 seconds", "3G"),
    "4g": ("about 2 seconds", "4G"),
    "wifi": ("about 1 second", "Wi-Fi"),
}


def load_note(network: str) -> str:
    duration, label = LOAD.get(network, LOAD["4g"])
    return f"(The page took {duration} to load on your {label} connection.)"


def _item(item: Item, language: str, cta: str, one_tap: bool) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name(language),
        "price_inr": item.price_inr,
        "description": item.description(language),
        "cta": cta,
        "one_tap": one_tap,
    }


def menu_json(variant: str, language: str, banner_text: str | None) -> dict[str, Any]:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    t = TEXT["hi" if language == "hi" else "en"]
    by_section = {s: [i for i in CATALOG if i.section == s] for s in ("chai", "snacks", "combos")}
    sections: list[dict[str, Any]] = []
    if variant == "combo_first":
        combo = next(i for i in CATALOG if i.id == COMBO_ID)
        sections.append(
            {
                "id": "featured",
                "title": t["featured"],
                "items": [_item(combo, language, t["add_combo"], True)],
            }
        )
        order = ("chai", "snacks")
    else:
        order = ("chai", "snacks", "combos")
    for section in order:
        sections.append(
            {
                "id": section,
                "title": t[section],
                "items": [_item(i, language, t["add"], False) for i in by_section[section]],
            }
        )
    return {"variant": variant, "language": language, "banner": banner_text, "sections": sections}


def snapshot_text(menu: dict[str, Any], network: str) -> str:
    t = TEXT["hi" if menu["language"] == "hi" else "en"]
    lines = [load_note(network)]
    if menu["banner"]:
        lines.append(f"[{menu['banner']}]")
    lines.append(t["title"])
    for section in menu["sections"]:
        lines.append("")
        lines.append(section["title"])
        for item in section["items"]:
            lines.append(
                f"  • {item['name']} — ₹{item['price_inr']} — {item['description']}  [{item['cta']}]"
            )
    return "\n".join(lines) + "\n"


def render(variant: str, *, language: str, banner_text: str | None, network: str) -> RenderedPage:
    menu = menu_json(variant, language, banner_text)
    snapshot = snapshot_text(menu, network)
    return RenderedPage(
        variant, language, menu, snapshot, hashlib.sha256(snapshot.encode("utf-8")).hexdigest()
    )
