"""Kulhad Corner as scenario #1 (D-018)."""

from __future__ import annotations

from collections.abc import Iterable

from flagtown.core.scenario import RenderedPage
from flagtown.stall import render as stall_render
from flagtown.stall.catalog import BY_ID, cart_value


class KulhadCorner:
    key = "kulhad_corner"
    variants = stall_render.VARIANTS
    item_ids = frozenset(BY_ID)

    def render(
        self, variant: str, *, language: str, banner_text: str | None, network: str
    ) -> RenderedPage:
        return stall_render.render(
            variant, language=language, banner_text=banner_text, network=network
        )

    def cart_value(self, item_ids: Iterable[str]) -> int:
        return cart_value(tuple(item_ids))


KULHAD_CORNER = KulhadCorner()
