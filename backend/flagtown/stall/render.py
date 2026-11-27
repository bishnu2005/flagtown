"""Render Kulhad Corner for one variant (B10): menu JSON plus a deterministic text snapshot.

- `a_la_carte`: Chai → Snacks → Combos, every item with an "Add" button.
- `combo_first`: a "Today's pick ⭐" hero with the combo and a one-tap "Add combo", then Chai →
  Snacks. The combo isn't repeated.
Nothing is pre-selected. There are no timers, no scarcity lines and no discounts. The first
line is a load note that depends only on the network, never on the variant.

The rendering itself is generic (scenarios.ScenarioPack). This module keeps Kulhad Corner's
names for the code and tests that use them.
"""

from __future__ import annotations

from typing import Any

from flagtown.core.scenario import RenderedPage
from flagtown.scenarios import get_scenario

_PACK = get_scenario("kulhad_corner")
VARIANTS: tuple[str, ...] = _PACK.variants


def load_note(network: str) -> str:
    return _PACK.load_note(network)


def menu_json(variant: str, language: str, banner_text: str | None) -> dict[str, Any]:
    return _PACK.menu_json(variant, language, banner_text)


def snapshot_text(menu: dict[str, Any], network: str) -> str:
    return _PACK.snapshot_text(menu, network)


def render(variant: str, *, language: str, banner_text: str | None, network: str) -> RenderedPage:
    return _PACK.render(variant, language=language, banner_text=banner_text, network=network)
