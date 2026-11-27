"""Gate 1 · the FlagsmithGateway contract, run against the fake (B8).

Every gateway (fake or real) must behave this way; the simulation engine relies on it.
The real SdkGateway is exercised live by test_smoke_live.py.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest

from flagtown.flags.fake_gateway import FakeGateway
from flagtown.flags.gateway import CONTROL_VALUE, VARIANTS, FlagsmithGateway

HINDI = {"preferred_language": "hi", "occupation": "teacher", "budget_inr": 60, "network": "4g"}
ENGLISH = {"preferred_language": "en", "occupation": "nurse", "budget_inr": 80, "network": "wifi"}


@pytest.fixture(params=["fake"])
def gateway(request: pytest.FixtureRequest) -> FlagsmithGateway:
    return FakeGateway("development")


def fresh_id() -> str:
    return f"ft-dev-ct{uuid.uuid4().hex[:6]}"


def test_gateway_satisfies_the_protocol(gateway: FlagsmithGateway) -> None:
    assert isinstance(gateway, FlagsmithGateway)
    assert gateway.environment == "development"


def test_assignment_is_one_of_the_two_layouts(gateway: FlagsmithGateway) -> None:
    assignment = asyncio.run(gateway.get_experiment_flag(fresh_id(), ENGLISH))
    assert assignment.in_experiment is True
    assert assignment.variant in VARIANTS
    assert assignment.variant_key
    assert assignment.excluded_reason is None
    assert isinstance(assignment.experiment_id, int)


def test_assignment_is_stable_for_an_identity(gateway: FlagsmithGateway) -> None:
    identifier = fresh_id()

    async def twice() -> tuple[str | None, str | None]:
        first = await gateway.get_experiment_flag(identifier, ENGLISH)
        second = await gateway.get_experiment_flag(identifier, ENGLISH)
        return first.variant, second.variant

    first, second = asyncio.run(twice())
    assert first == second


def test_control_is_served_as_a_la_carte_with_the_control_key(gateway: FlagsmithGateway) -> None:
    async def many() -> list:
        return [await gateway.get_experiment_flag(fresh_id(), ENGLISH) for _ in range(40)]

    assignments = asyncio.run(many())
    control = [a for a in assignments if a.variant == CONTROL_VALUE]
    treated = [a for a in assignments if a.variant == "combo_first"]
    assert control and treated
    assert {a.variant_key for a in control} == {"control"}
    assert {a.variant_key for a in treated} == {"combo_first"}


def test_identity_flags_carry_menu_language_and_festival_banner(
    gateway: FlagsmithGateway,
) -> None:
    flags = asyncio.run(gateway.get_identity_flags(fresh_id(), ENGLISH))
    assert flags.menu_language == "en"
    assert flags.festival_banner.enabled is False
    assert isinstance(flags.festival_banner.text, str)


def test_hindi_readers_get_the_hi_language_override(gateway: FlagsmithGateway) -> None:
    flags = asyncio.run(gateway.get_identity_flags(fresh_id(), HINDI))
    assert flags.menu_language == "hi"


def test_conversion_is_tracked_with_the_same_identifier(gateway: FlagsmithGateway) -> None:
    identifier = fresh_id()

    async def visit() -> None:
        await gateway.get_experiment_flag(identifier, ENGLISH)
        await gateway.track_event(identifier, "add_to_cart", value=30)

    asyncio.run(visit())  # must not raise; the fake also records it
    if isinstance(gateway, FakeGateway):
        assert [(c.identifier, c.value) for c in gateway.counted_conversions] == [(identifier, 30)]


def test_flush_and_close_are_safe_to_repeat(gateway: FlagsmithGateway) -> None:
    async def shutdown() -> None:
        await gateway.flush()
        await gateway.close()
        await gateway.close()

    asyncio.run(shutdown())
