"""Gate 0 · configuration (B7): loads from `.env.example` defaults; a missing key fails clearly."""

from __future__ import annotations

from pathlib import Path

import pytest
from dotenv import dotenv_values

from flagtown.config import Settings, load_settings
from flagtown.core.errors import ConfigError

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"
EXAMPLE = {key: value or "" for key, value in dotenv_values(ENV_EXAMPLE).items()}
REQUIRED_KEYS = sorted(key for key, value in EXAMPLE.items() if value)


def env_file_without(tmp_path: Path, key: str) -> Path:
    lines = [
        line for line in ENV_EXAMPLE.read_text().splitlines() if not line.startswith(f"{key}=")
    ]
    path = tmp_path / ".env"
    path.write_text("\n".join(lines) + "\n")
    return path


def env_file_with(tmp_path: Path, **overrides: str) -> Path:
    lines = []
    for line in ENV_EXAMPLE.read_text().splitlines():
        key = line.split("=", 1)[0]
        lines.append(f"{key}={overrides[key]}" if key in overrides else line)
    path = tmp_path / ".env"
    path.write_text("\n".join(lines) + "\n")
    return path


def test_env_example_inline_comments_read_as_blank() -> None:
    # `FLAGSMITH_API_URL=      # blank = SDK SaaS default` must read as blank, not as the comment.
    assert EXAMPLE["FLAGSMITH_API_URL"] == ""
    assert EXAMPLE["LLM_MODEL"] == ""
    assert EXAMPLE["LLM_PROVIDER"] == "groq"


def test_config_loads_from_env_example_defaults(clean_env: pytest.MonkeyPatch) -> None:
    s = load_settings(env_file=ENV_EXAMPLE)
    assert s.app_env == "development"
    assert s.api_host == "127.0.0.1"
    assert s.api_port == 8000
    assert s.cors_origin_list == ["http://localhost:5173", "http://localhost:3000"]
    assert s.flagsmith_api_url is None
    assert s.flagsmith_env_key_development is None
    assert s.flagsmith_env_key_production is None
    assert s.flagsmith_env_key_calibration is None
    assert s.flagsmith_admin_api_key is None
    assert s.flagsmith_project_id is None
    assert s.flagsmith_experiment_flag == "stall_menu_layout"
    assert s.flagsmith_metric_event == "add_to_cart"
    assert s.flagsmith_festival_flag == "stall_festival_banner"
    assert s.flagsmith_language_flag == "stall_menu_language"
    assert s.flagsmith_events_max_buffer == 1
    assert s.llm_provider == "groq"
    assert s.llm_base_url == "https://api.groq.com/openai/v1"
    assert s.llm_api_key is None
    assert s.llm_model is None
    assert s.llm_temperature == 0.7
    assert s.llm_max_tokens == 300
    assert s.llm_timeout_s == 30
    assert s.llm_concurrency == 6
    assert s.llm_max_rpm == 30
    assert s.sim_default_population == 400
    assert s.sim_spawn_interval_ms == 350
    assert s.sim_seed == 42
    assert s.world_poll_interval_s == 3
    assert s.database_url == "sqlite:///./data/flagtown.db"
    assert s.runs_dir == Path("./runs")
    assert s.stall_environment == "calibration"


def test_every_setting_is_documented_in_env_example() -> None:
    assert {name.upper() for name in Settings.model_fields} == set(EXAMPLE)


def test_missing_required_key_gives_clear_error(
    clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with pytest.raises(ConfigError) as excinfo:
        load_settings(env_file=env_file_without(tmp_path, "DATABASE_URL"))
    message = str(excinfo.value)
    assert "missing DATABASE_URL" in message
    assert ".env.example" in message


@pytest.mark.parametrize("key", REQUIRED_KEYS)
def test_every_non_blank_example_key_is_required(
    clean_env: pytest.MonkeyPatch, tmp_path: Path, key: str
) -> None:
    with pytest.raises(ConfigError, match=rf"missing {key}\b"):
        load_settings(env_file=env_file_without(tmp_path, key))


def test_no_env_file_lists_every_missing_key_and_the_fix(
    clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with pytest.raises(ConfigError) as excinfo:
        load_settings(env_file=tmp_path / "does-not-exist.env")
    message = str(excinfo.value)
    for key in REQUIRED_KEYS:
        assert f"missing {key}" in message
    assert "make setup" in message


def test_invalid_value_names_the_key(clean_env: pytest.MonkeyPatch, tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="API_PORT"):
        load_settings(env_file=env_file_with(tmp_path, API_PORT="eighty"))


def test_stall_page_can_never_point_at_production(
    clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # B16 + A6: real humans only ever land in Calibration, never in the Production experiment.
    with pytest.raises(ConfigError, match="STALL_ENVIRONMENT"):
        load_settings(env_file=env_file_with(tmp_path, STALL_ENVIRONMENT="production"))


def test_secrets_are_hidden_in_repr_and_dumps(
    clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_key = "ser." + "Zq7Lm2" * 4
    s = load_settings(env_file=env_file_with(tmp_path, FLAGSMITH_ENV_KEY_DEVELOPMENT=fake_key))
    assert s.flagsmith_env_key_development is not None
    assert s.flagsmith_env_key_development.get_secret_value() == fake_key
    assert fake_key not in repr(s)
    assert fake_key not in str(s.model_dump())
