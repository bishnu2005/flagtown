"""Gate 8 · the calibration page (B16): real people, Calibration only, no personal data.

The page runs against FakeGateways here, so no Flagsmith or network is involved.
"""

from __future__ import annotations

import hashlib
import re
from html import unescape

import pytest
from fastapi.testclient import TestClient

from flagtown.core.errors import ConfigError
from flagtown.flags.fake_gateway import Conversion, FakeGateway
from flagtown.main import create_app
from flagtown.scenarios import get_scenario

PACK = get_scenario("kulhad_corner")


def app_client(settings) -> tuple[TestClient, dict[str, FakeGateway]]:
    fakes: dict[str, FakeGateway] = {}

    def factory(env, _s):
        fakes.setdefault(env, FakeGateway(env))
        return fakes[env]

    return TestClient(create_app(settings, gateway_factory=factory)), fakes


def visitor_for(variant: str) -> str:
    """A visitor cookie whose identifier the fake gateway buckets into `variant`."""
    probe = FakeGateway("calibration")
    for n in range(1000):
        vid = hashlib.sha256(str(n).encode()).hexdigest()[:32]
        if probe.bucket(f"ft-human-{vid[:12]}", PACK.experiment.flag, PACK.variants) == variant:
            return vid
    raise AssertionError("no visitor found")


def page_as(client: TestClient, vid: str | None) -> str:
    client.cookies.clear()
    if vid is not None:
        client.cookies.set("ft_vid", vid)
    response = client.get("/stall")
    assert response.status_code == 200, response.text
    return response.text


def shown(html: str) -> list[tuple[str, str]]:
    return sorted(re.findall(r'data-item="([a-z0-9_]+)" data-price="(\d+)"', html))


def test_the_page_sets_a_stable_private_visitor_cookie(settings) -> None:
    client, fakes = app_client(settings)
    with client:
        first = client.get("/stall")
        assert first.status_code == 200 and first.headers["content-type"].startswith("text/html")
        cookie = first.cookies.get("ft_vid")
        assert cookie and re.fullmatch(r"[0-9a-f]{32}", cookie)
        set_cookie = first.headers["set-cookie"].lower()
        assert "httponly" in set_cookie and "samesite=lax" in set_cookie
        identifier = f"ft-human-{cookie[:12]}"
        assert f'"{identifier}"' in first.text
        client.cookies.clear()
        client.cookies.set("ft_vid", cookie)
        again = client.get("/stall")
        assert "set-cookie" not in again.headers  # the same visitor keeps their cookie
        assert f'"{identifier}"' in again.text
        fake = fakes["calibration"]
        assert list(fake.exposures) == [identifier]  # exposed once, same variation
        assert fake.traits[identifier] == {"population": "human"}
        client.cookies.clear()
        client.cookies.set("ft_vid", "not-a-visitor")
        replaced = client.get("/stall").cookies.get("ft_vid")
        assert replaced and re.fullmatch(r"[0-9a-f]{32}", replaced)


@pytest.mark.parametrize("variant", PACK.variants)
def test_each_variant_renders_for_a_forced_identity(settings, variant: str) -> None:
    client, _ = app_client(settings)
    with client:
        html = page_as(client, visitor_for(variant))
    text = unescape(html)
    assert ('data-section="featured"' in html) is (variant == "combo_first")
    if variant == "combo_first":
        assert "Today's pick ⭐" in text and "Add combo" in text
    else:
        assert 'data-section="combos"' in html and "Today's pick" not in text
    assert shown(html) == sorted((i.id, str(i.price)) for i in PACK.items())  # same items, prices
    assert "KULHAD CORNER · chai & snacks" in text


def test_both_variants_show_identical_items_and_prices(settings) -> None:
    client, _ = app_client(settings)
    with client:
        pages = [page_as(client, visitor_for(v)) for v in PACK.variants]
    assert shown(pages[0]) == shown(pages[1])


def test_add_to_cart_sends_the_right_value_once(settings) -> None:
    client, fakes = app_client(settings)
    with client:
        page = client.get("/stall")
        identifier = f"ft-human-{page.cookies.get('ft_vid')[:12]}"
        cart = {"identifier": identifier, "environment": "calibration", "items": ["masala_chai"]}
        first = client.post("/api/stall/cart", json=cart)
        assert first.json() == {"cart_value_inr": 20, "tracked": True}
        fake = fakes["calibration"]
        assert fake.counted_conversions == [Conversion(identifier, "add_to_cart", 20)]
        second = client.post("/api/stall/cart", json={**cart, "items": ["samosa"]})
        assert second.json() == {"cart_value_inr": 15, "tracked": False}  # one per visitor
        assert len(fake.conversions) == 1


def test_synthetic_identifiers_and_production_are_refused(settings, settings_factory) -> None:
    client, _ = app_client(settings)
    with client:
        synthetic = {
            "identifier": "ft-cal-abcd-c0001",
            "environment": "calibration",
            "items": ["samosa"],
        }
        assert client.post("/api/stall/cart", json=synthetic).status_code == 403
        prod = {
            "identifier": "ft-human-0123456789ab",
            "environment": "production",
            "items": ["samosa"],
        }
        assert client.post("/api/stall/cart", json=prod).status_code == 403
    with pytest.raises(ConfigError):
        settings_factory(STALL_ENVIRONMENT="production")  # the page can't even be pointed there


def test_the_page_collects_no_personal_data(settings) -> None:
    client, _ = app_client(settings)
    with client:
        html = client.get("/stall").text
    assert "Hackathon experiment · no personal data collected · no payment taken" in html
    assert "<input" not in html and "<form" not in html and "<textarea" not in html
    assert not re.search(r'(src|href)="https?:', html)  # no third-party resources
    assert 'fetch("/api/stall/cart"' in html


def test_the_page_is_listed_in_the_contract(settings) -> None:
    from support.api import ROUTES_BY_PHASE, app_routes

    client, _ = app_client(settings)
    with client:
        assert ROUTES_BY_PHASE[8] <= app_routes(client.app)
