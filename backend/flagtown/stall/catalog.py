"""Kulhad Corner's catalog (B10), read from its scenario pack (D-030).

Every variant shows identical items at identical prices. The combo costs exactly cutting
chai + samosa (₹15 + ₹15 = ₹30), so there's no discount: only order and prominence differ.
The data lives in scenarios/kulhad_corner/scenario.yaml, and this module is a typed view of
it for code that wants Python objects.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from flagtown.scenarios import get_scenario

_PACK = get_scenario("kulhad_corner")


@dataclass(frozen=True)
class Item:
    id: str
    name_en: str
    name_hi: str
    price_inr: int
    section: str  # chai | snacks | combos
    description_en: str
    description_hi: str

    def name(self, language: str) -> str:
        return self.name_hi if language == "hi" else self.name_en

    def description(self, language: str) -> str:
        return self.description_hi if language == "hi" else self.description_en


CATALOG: tuple[Item, ...] = tuple(
    Item(
        i.id,
        i.name["en"],
        i.name["hi"],
        i.price,
        i.section,
        i.description["en"],
        i.description["hi"],
    )
    for i in _PACK.items()
)
BY_ID: dict[str, Item] = {item.id: item for item in CATALOG}
COMBO_ID = _PACK.spec.bundle.item if _PACK.spec.bundle else "combo_chai_samosa"


def cart_value(item_ids: Iterable[str]) -> int:
    """Server-side cart value in ₹. Unknown ids are ignored (the caller has already dropped them)."""
    return _PACK.cart_value(item_ids)
