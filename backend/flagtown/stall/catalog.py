"""Kulhad Corner's catalog (B10): identical items and prices in every variant.

The combo costs exactly cutting chai + samosa (₹15 + ₹15 = ₹30), so there's no discount.
Only order and prominence differ between variants.
"""

from __future__ import annotations

from dataclasses import dataclass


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


CATALOG: tuple[Item, ...] = (
    Item(
        "cutting_chai",
        "Cutting chai",
        "कटिंग चाय",
        15,
        "chai",
        "Half glass of strong ginger chai",
        "आधा गिलास कड़क अदरक वाली चाय",
    ),
    Item(
        "masala_chai",
        "Masala chai",
        "मसाला चाय",
        20,
        "chai",
        "Chai with fresh spices",
        "ताज़े मसाले वाली चाय",
    ),
    Item(
        "elaichi_chai",
        "Elaichi chai",
        "इलायची चाय",
        20,
        "chai",
        "Cardamom chai, lightly sweet",
        "इलायची वाली हल्की मीठी चाय",
    ),
    Item(
        "filter_coffee",
        "Filter coffee",
        "फ़िल्टर कॉफ़ी",
        20,
        "chai",
        "South Indian filter coffee",
        "दक्षिण भारतीय फ़िल्टर कॉफ़ी",
    ),
    Item("samosa", "Samosa", "समोसा", 15, "snacks", "Hot potato samosa", "गरमा-गरम आलू समोसा"),
    Item(
        "vada_pav",
        "Vada pav",
        "वड़ा पाव",
        20,
        "snacks",
        "Mumbai vada pav with chutney",
        "चटनी के साथ मुंबई वड़ा पाव",
    ),
    Item(
        "bun_maska", "Bun maska", "बन मस्का", 25, "snacks", "Soft bun with butter", "मक्खन लगा नरम बन"
    ),
    Item("poha", "Poha", "पोहा", 30, "snacks", "Light poha with peanuts", "मूंगफली वाला हल्का पोहा"),
    Item(
        "combo_chai_samosa",
        "Chai + Samosa combo",
        "चाय + समोसा कॉम्बो",
        30,
        "combos",
        "Cutting chai with a hot samosa",
        "कटिंग चाय के साथ गरम समोसा",
    ),
)
BY_ID: dict[str, Item] = {item.id: item for item in CATALOG}
COMBO_ID = "combo_chai_samosa"


def cart_value(item_ids: list[str] | tuple[str, ...]) -> int:
    """Server-side cart value in ₹. Unknown ids are ignored (the caller has already dropped them)."""
    return sum(BY_ID[i].price_inr for i in item_ids if i in BY_ID)
