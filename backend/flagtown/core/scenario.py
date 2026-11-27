"""The Scenario interface (D-018): everything that's specific to one business experiment.

The engine (personas → Flagsmith assignment → render → LLM decision → events → Mayor) is
generic. A scenario supplies what the person sees and what a conversion is worth. Kulhad
Corner (stall/scenario.py) is scenario #1. A checkout page or a lesson screen would be
another class with the same shape.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class RenderedPage:
    variant: str
    language: str
    menu: dict[str, Any]  # structured page for a future storefront UI
    snapshot: str  # exactly what the citizen reads, top to bottom
    snapshot_sha256: str


class Scenario(Protocol):
    key: str
    variants: tuple[str, ...]
    item_ids: frozenset[str]

    def render(
        self, variant: str, *, language: str, banner_text: str | None, network: str
    ) -> RenderedPage: ...

    def cart_value(self, item_ids: Iterable[str]) -> int: ...
