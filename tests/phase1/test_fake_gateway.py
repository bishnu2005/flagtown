"""Gate 1 · FakeGateway: deterministic 50/50 bucketing (B8) and recorded calls."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter

from flagtown.flags.fake_gateway import FakeGateway
from flagtown.flags.gateway import VARIANTS

IDS = [f"ft-dev-test-c{n:04d}" for n in range(1000)]

ASSIGN_ALL = """
import asyncio, hashlib, json
from flagtown.flags.fake_gateway import FakeGateway
ids = [f"ft-dev-test-c{n:04d}" for n in range(1000)]
async def main():
    gw = FakeGateway("development")
    return {i: (await gw.get_experiment_flag(i, {})).variant for i in ids}
print(hashlib.sha256(json.dumps(asyncio.run(main()), sort_keys=True).encode()).hexdigest())
"""


def assign_all(gateway: FakeGateway) -> dict[str, str | None]:
    async def main() -> dict[str, str | None]:
        return {i: (await gateway.get_experiment_flag(i, {})).variant for i in IDS}

    return asyncio.run(main())


def digest(assignments: dict[str, str | None]) -> str:
    return hashlib.sha256(json.dumps(assignments, sort_keys=True).encode()).hexdigest()


def test_fake_buckets_1000_ids_between_45_and_55_percent() -> None:
    counts = Counter(assign_all(FakeGateway("development")).values())
    assert set(counts) == set(VARIANTS)
    for variant in VARIANTS:
        assert 450 <= counts[variant] <= 550, counts


def test_fake_bucketing_is_deterministic_across_runs_and_processes() -> None:
    first = assign_all(FakeGateway("development"))
    assert assign_all(FakeGateway("development")) == first
    # A new interpreter with a different hash seed must agree too (no reliance on hash()).
    for seed in ("0", "4242"):
        result = subprocess.run(
            [sys.executable, "-c", ASSIGN_ALL],
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=True,
        )
        assert result.stdout.strip() == digest(first)


def test_fake_records_every_call_in_order() -> None:
    gateway = FakeGateway("development")

    async def main() -> None:
        await gateway.get_identity_flags("ft-dev-test-a", {"preferred_language": "en"})
        await gateway.get_experiment_flag("ft-dev-test-a", {"preferred_language": "en"})
        await gateway.track_event("ft-dev-test-a", "add_to_cart", value=30)
        await gateway.flush()
        await gateway.close()

    asyncio.run(main())
    assert [call.name for call in gateway.calls] == [
        "get_identity_flags",
        "get_experiment_flag",
        "track_event",
        "flush",
        "close",
    ]
    assert gateway.calls[2].identifier == "ft-dev-test-a"


def test_fake_keeps_the_first_exposure_per_identity() -> None:
    gateway = FakeGateway("development")

    async def main() -> None:
        for _ in range(3):
            await gateway.get_experiment_flag("ft-dev-test-b", {})

    asyncio.run(main())
    assert len(gateway.exposures) == 1  # Flagsmith dedupes exposures per identity


def test_fake_counts_a_conversion_only_after_an_exposure() -> None:
    gateway = FakeGateway("development")

    async def main() -> None:
        await gateway.track_event("ft-dev-test-early", "add_to_cart", value=15)
        await gateway.get_experiment_flag("ft-dev-test-late", {})
        await gateway.track_event("ft-dev-test-late", "add_to_cart", value=30)

    asyncio.run(main())
    assert [c.identifier for c in gateway.conversions] == ["ft-dev-test-early", "ft-dev-test-late"]
    assert [c.identifier for c in gateway.counted_conversions] == ["ft-dev-test-late"]


def test_fake_excludes_everyone_when_the_experiment_is_not_running() -> None:
    gateway = FakeGateway("development", experiment_running=False)
    assignment = asyncio.run(gateway.get_experiment_flag("ft-dev-test-c", {}))
    assert assignment.in_experiment is False
    assert assignment.variant is None
    assert assignment.excluded_reason == "not_in_running_experiment"
    assert gateway.exposures == {}
