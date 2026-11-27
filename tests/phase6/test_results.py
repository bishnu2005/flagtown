"""Gate 6 (B15.1) · the official result: Flagsmith's results payload mapped faithfully, or typed in.

The payload shape here is the one the Development experiment returned on 2026-11-27 (D-026).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import respx
from support.mayor import store_run
from typer.testing import CliRunner

from flagtown.cli import app as cli_app
from flagtown.core.errors import FlagTownError
from flagtown.mayor.results import fetch_result, result_from_payload
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo

EXPERIMENT = {
    "id": 1447,
    "name": "Combo-first menu",
    "status": "running",
    "metrics": [{"id": 1787, "metric": 1511, "metric_name": "Add to cart"}],
}
PAYLOAD = {
    "results": {
        "as_of": "2026-11-27T15:24:16.820586Z",
        "is_final": False,
        "payload": {
            "metrics": [
                {
                    "metric_id": 1511,
                    "variants": {
                        "control": {"n": 4, "sum": 3.0, "sum_squares": 3.0},
                        "combo_first": {"n": 3, "sum": 3.0, "sum_squares": 3.0},
                    },
                    "inference": {"combo_first": None},
                }
            ],
            "srm_p_value": None,
        },
    }
}


def test_flagsmith_payload_maps_control_to_a_la_carte() -> None:
    body = result_from_payload(EXPERIMENT, PAYLOAD)
    assert body.source == "flagsmith_api" and body.experiment_id == 1447
    assert (
        body.variants["a_la_carte"].exposures == 4 and body.variants["a_la_carte"].conversions == 3
    )
    assert body.variants["combo_first"].conversion_rate == pytest.approx(1.0)
    assert body.win_probability is None  # inference not available yet: not guessed
    assert body.raw["results"]["is_final"] is False


def test_more_events_than_identities_is_refused() -> None:
    payload = json.loads(json.dumps(PAYLOAD))
    payload["results"]["payload"]["metrics"][0]["variants"]["control"]["sum"] = 9.0
    with pytest.raises(FlagTownError) as excinfo:
        result_from_payload(EXPERIMENT, payload)
    assert excinfo.value.code == "ambiguous_result"


def test_no_metric_data_is_an_error() -> None:
    with pytest.raises(FlagTownError) as excinfo:
        result_from_payload(EXPERIMENT, {"results": {"payload": {"metrics": []}}})
    assert excinfo.value.code == "no_result"


@respx.mock
def test_fetch_reads_the_experiment_results_endpoint(settings_factory) -> None:
    settings = settings_factory(FLAGSMITH_ADMIN_API_KEY="admin." + "Kx9Pq2Lm" * 4)
    base = "https://api.flagsmith.com/api/v1"
    respx.get(f"{base}/environments/").respond(
        json=[{"name": "Development", "api_key": "DEVCLIENT"}]
    )
    respx.get(f"{base}/environments/DEVCLIENT/experiments/").respond(json=[EXPERIMENT])
    route = respx.get(f"{base}/environments/DEVCLIENT/experiments/1447/results/").respond(
        json=PAYLOAD
    )
    body = fetch_result(settings, "development")
    assert route.called and body.variants["combo_first"].exposures == 3


def test_cli_record_from_json_and_the_brief_reads_it(settings, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("FLAGTOWN_ENV_FILE", str(tmp_path / ".env"))
    repo = Repo(make_engine(settings.database_url))
    run_id = store_run(repo)
    path = tmp_path / "result.json"
    path.write_text(
        json.dumps(
            {
                "experiment_id": 1447,
                "variants": {
                    "a_la_carte": {
                        "exposures": 180,
                        "conversions": 60,
                        "credible_interval": [0.27, 0.40],
                    },
                    "combo_first": {
                        "exposures": 190,
                        "conversions": 95,
                        "credible_interval": [0.43, 0.57],
                    },
                },
                "win_probability": {"combo_first": 0.99},
                "entered_by": "asha",
            }
        )
    )
    result = CliRunner().invoke(cli_app, ["results", "record", run_id, "--from-json", str(path)])
    assert result.exit_code == 0, result.output
    stored = repo.latest_flagsmith_result(run_id)
    assert stored.source == "entered_from_dashboard" and stored.experiment_id == 1447

    path.write_text(json.dumps({"variants": {"a_la_carte": {"exposures": 1, "conversions": 2}}}))
    bad = CliRunner().invoke(cli_app, ["results", "record", run_id, "--from-json", str(path)])
    assert bad.exit_code == 1 and "Not recorded" in bad.output


def test_cli_record_interactively(settings, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("FLAGTOWN_ENV_FILE", str(tmp_path / ".env"))
    repo = Repo(make_engine(settings.database_url))
    run_id = store_run(repo)
    answers = "\n".join(
        ["200", "80", "33", "47", "200", "104", "45", "59", "97", "asha", "", "1447"]
    )
    result = CliRunner().invoke(cli_app, ["results", "record", run_id], input=answers + "\n")
    assert result.exit_code == 0, result.output
    payload = json.loads(repo.latest_flagsmith_result(run_id).payload_json)
    assert payload["variants"]["combo_first"] == {
        "exposures": 200,
        "conversions": 104,
        "conversion_rate": None,
        "credible_interval": [0.45, 0.59],
    }
    assert payload["win_probability"] == {"combo_first": 0.97}
