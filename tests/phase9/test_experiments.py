"""D-040: an ended Flagsmith experiment is never restarted, and a run's result is read from the
experiment its citizens entered.

Found before the Gemini run: provisioning and results looked experiments up by name, so ending
"Combo-first menu" and provisioning again would have restarted it, mixing the abandoned run's
identities with the new run's.
"""

from __future__ import annotations

import respx

from flagtown.flags.experiments import latest_experiment, next_name, open_experiment
from flagtown.mayor.results import fetch_result
from flagtown.scenarios import get_scenario

FLAG, NAME = "stall_menu_layout", "Combo-first menu"
ENDED = {
    "id": 1541,
    "name": NAME,
    "status": "running",
    "ended_at": "2026-11-28T07:00:00Z",
    "feature": {"name": FLAG},
}
OTHER = {
    "id": 1540,
    "name": "Recommended-first recharge",
    "status": "running",
    "ended_at": None,
    "feature": {"name": "recharge_page_layout"},
}


def test_an_ended_experiment_is_not_open_and_the_next_one_gets_a_number() -> None:
    assert open_experiment([ENDED, OTHER], FLAG, NAME) is None
    assert next_name([ENDED, OTHER], FLAG, NAME) == "Combo-first menu #2"
    second = {
        "id": 1600,
        "name": "Combo-first menu #2",
        "status": "running",
        "ended_at": None,
        "feature": {"name": FLAG},
    }
    assert open_experiment([ENDED, second, OTHER], FLAG, NAME)["id"] == 1600
    assert latest_experiment([ENDED, second], FLAG, NAME)["id"] == 1600
    assert next_name([], FLAG, NAME) == NAME


class AdminWith:
    def __init__(self, experiments):
        self._experiments = experiments

    def __call__(self, settings):
        return self

    def environment_key(self, name):
        return "PRODKEY"

    def features(self):
        return [
            {
                "name": FLAG,
                "id": 307469,
                "multivariate_options": [{"key": "combo_first", "id": 38283}],
            }
        ]

    def segments(self):
        return [{"name": n} for n in ("budget_students", "slow_network", "hindi_readers")]

    def metrics(self, key):
        return [{"id": 1610, "name": "Add to cart", "definition": {"event": "add_to_cart"}}]

    def experiments(self, key):
        return self._experiments

    def close(self):
        pass


def test_provisioning_after_an_ended_experiment_creates_a_new_one_and_never_restarts_it(
    settings_factory, monkeypatch
) -> None:
    from flagtown.flags import provision as provision_module

    settings = settings_factory(FLAGSMITH_PROJECT_ID="56798")

    monkeypatch.setattr(provision_module, "AdminApi", AdminWith([ENDED]))
    steps = provision_module.provision(
        settings,
        "production",
        dry_run=True,
        echo=lambda _: None,
        scenario=get_scenario("kulhad_corner"),
    )
    said = "\n".join(f"{s.description} :: {s.command}" for s in steps)
    assert "create experiment Combo-first menu #2" in said
    assert "/experiments/1541/start/" not in said, "the ended experiment must stay ended"


def test_provisioning_leaves_a_running_experiment_alone(settings_factory, monkeypatch) -> None:
    from flagtown.flags import provision as provision_module

    settings = settings_factory(FLAGSMITH_PROJECT_ID="56798")

    running = {**ENDED, "ended_at": None}
    monkeypatch.setattr(provision_module, "AdminApi", AdminWith([running]))
    steps = provision_module.provision(
        settings,
        "production",
        dry_run=True,
        echo=lambda _: None,
        scenario=get_scenario("kulhad_corner"),
    )
    assert not any("experiment" in s.description for s in steps)


@respx.mock
def test_results_are_read_from_the_experiment_the_run_recorded(settings_factory) -> None:
    settings = settings_factory(
        FLAGSMITH_ADMIN_API_KEY="admin." + "Kx9Pq2Lm" * 4, FLAGSMITH_PROJECT_ID="56798"
    )
    base = "https://api.flagsmith.com/api/v1"
    second = {
        "id": 1600,
        "name": "Combo-first menu #2",
        "status": "running",
        "ended_at": None,
        "feature": {"name": FLAG},
    }
    respx.get(f"{base}/environments/").respond(json=[{"name": "Production", "api_key": "PRODKEY"}])
    respx.get(f"{base}/environments/PRODKEY/experiments/").respond(json=[ENDED, second])
    old = respx.get(f"{base}/environments/PRODKEY/experiments/1541/results/").respond(json={})
    payload = {
        "results": {
            "payload": {
                "metrics": [
                    {
                        "variants": {
                            "control": {"n": 4, "sum": 1.0},
                            "combo_first": {"n": 4, "sum": 2.0},
                        }
                    }
                ]
            }
        }
    }
    new = respx.get(f"{base}/environments/PRODKEY/experiments/1600/results/").respond(json=payload)
    body = fetch_result(settings, "production", get_scenario("kulhad_corner"), experiment_id=1600)
    assert new.called and not old.called and body.experiment_id == 1600
    fetch_result(settings, "production", get_scenario("kulhad_corner"))  # no id: the open one
    assert new.call_count == 2 and not old.called


def test_a_live_run_without_admin_access_still_starts(settings) -> None:
    from flagtown.sim.runner import RunManager
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    manager = RunManager(settings, repo=Repo(make_engine(settings.database_url)))
    assert manager.experiment_in("production", get_scenario("kulhad_corner")) is None


def test_a_production_run_refuses_to_start_without_a_running_experiment(
    settings_factory, monkeypatch
) -> None:
    """Run 10 started with no experiment open: all 400 citizens were turned away (D-042)."""
    import asyncio

    import pytest

    from flagtown.core.errors import FlagTownError
    from flagtown.flags.fake_gateway import FakeGateway
    from flagtown.flags.gateway import GatewayRegistry
    from flagtown.sim.runner import RunManager
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    settings = settings_factory(
        FLAGSMITH_ADMIN_API_KEY="admin." + "Kx9Pq2Lm" * 4,
        FLAGSMITH_PROJECT_ID="56798",
        LLM_API_KEY="test-key",
        LLM_MODEL="test-model",
        FLAGSMITH_ENV_KEY_PRODUCTION="ser." + "Ab12Cd34" * 3,
    )
    registry = GatewayRegistry(settings, factory=lambda env, _s: FakeGateway(env))
    manager = RunManager(settings, repo=Repo(make_engine(settings.database_url)), gateways=registry)
    monkeypatch.setattr(manager, "experiment_in", lambda env, pack: None)
    with pytest.raises(FlagTownError) as refused:
        asyncio.run(manager.start("production", 5, "live"))
    assert refused.value.code == "no_experiment" and manager.repo.list_runs() == []
