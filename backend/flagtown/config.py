"""Configuration (B7): one typed `Settings` object, loaded from the environment and `.env`.

Every key that has a value in `.env.example` is required (there are no hidden code defaults),
so a missing line fails fast with a message naming the key. Keys that are blank in
`.env.example` (secrets and ids you fill in later) are optional here and get checked by the
feature that needs them.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from flagtown.core.errors import ConfigError
from flagtown.core.redact import mask_secrets

FlagsmithEnv = Literal["development", "production", "calibration"]
FLAGSMITH_ENVS: tuple[FlagsmithEnv, ...] = ("development", "production", "calibration")
LlmProvider = Literal["groq", "openrouter", "ollama", "gemini", "mock"]
ReasoningEffort = Literal["none", "minimal", "low", "medium", "high"]

ENV_FILE_VAR = "FLAGTOWN_ENV_FILE"
DEFAULT_ENV_FILE = ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=DEFAULT_ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # `KEY=` (blank) counts as "not set"
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"]
    api_host: str
    api_port: int = Field(ge=1, le=65535)
    cors_origins: str

    flagsmith_api_url: str | None = None
    flagsmith_env_key_development: SecretStr | None = None
    flagsmith_env_key_production: SecretStr | None = None
    flagsmith_env_key_calibration: SecretStr | None = None
    flagsmith_admin_api_key: SecretStr | None = None
    flagsmith_project_id: int | None = None
    flagsmith_experiment_flag: str
    flagsmith_metric_event: str
    flagsmith_festival_flag: str
    flagsmith_language_flag: str
    flagsmith_events_max_buffer: int = Field(ge=1)
    scenario: str = Field(pattern=r"^[a-z0-9_]+$")

    llm_provider: LlmProvider
    llm_base_url: str
    llm_api_key: SecretStr | None = None
    llm_api_key_2: SecretStr | None = None  # failover keys: same provider and model (D-017)
    llm_api_key_3: SecretStr | None = None
    llm_model: str | None = None
    llm_reasoning_effort: ReasoningEffort | None = None  # sent only when set (Gemini, D-040)
    llm_temperature: float = Field(ge=0, le=2)
    llm_max_tokens: int = Field(ge=1)
    llm_timeout_s: float = Field(gt=0)
    llm_concurrency: int = Field(ge=1)
    llm_max_rpm: int = Field(ge=1)
    llm_max_tpm: int = Field(ge=1)
    llm_daily_token_budget: int = Field(ge=1)
    llm_fallback_base_url: str | None = None  # second provider: dev/test runs only (D-017)
    llm_fallback_api_key: SecretStr | None = None
    llm_fallback_model: str | None = None

    sim_default_population: int = Field(ge=1)
    sim_spawn_interval_ms: int = Field(ge=0)
    sim_seed: int
    world_poll_interval_s: float = Field(gt=0)

    database_url: str
    runs_dir: Path
    # B16 + A6: the human calibration page never points at Production.
    stall_environment: Literal["development", "calibration"]

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def llm_keys(self) -> list[str]:
        """Every configured key for the main provider, in failover order."""
        keys = (self.llm_api_key, self.llm_api_key_2, self.llm_api_key_3)
        return [k.get_secret_value() for k in keys if k is not None]

    def flagsmith_env_key(self, env: FlagsmithEnv) -> SecretStr | None:
        return getattr(self, f"flagsmith_env_key_{env}")

    @property
    def llm_configured(self) -> bool:
        """True when the chosen provider has what it needs to make a call."""
        if self.llm_provider == "mock":
            return True
        if not self.llm_model:
            return False
        if self.llm_provider == "ollama":  # local, no key needed
            return True
        return self.llm_api_key is not None


def _explain(exc: ValidationError, env_file: Path) -> str:
    missing: list[str] = []
    invalid: list[str] = []
    for err in exc.errors():
        key = str(err["loc"][0]).upper() if err["loc"] else "?"
        if err["type"] == "missing":
            missing.append(key)
        else:
            shown = mask_secrets(str(err.get("input")))
            invalid.append(f"{key}: {err['msg']} (got {shown!r})")
    lines = [f"Configuration problem (read from {env_file} and environment variables):"]
    lines += [f"  - missing {key}" for key in missing]
    lines += [f"  - {problem}" for problem in invalid]
    if missing:
        lines.append(
            "Fix: copy the missing lines from .env.example into your .env "
            "(`make setup` creates .env from .env.example if you don't have one)."
        )
    if invalid:
        lines.append("Fix: correct the values above; .env.example shows the expected format.")
    return "\n".join(lines)


def load_settings(env_file: str | os.PathLike[str] | None = None) -> Settings:
    """Load settings, or raise `ConfigError` listing every missing or invalid key.

    Order of precedence: real environment variables, then the env file. The env file is
    `env_file` if given, else `$FLAGTOWN_ENV_FILE`, else `./.env`.
    """
    path = Path(
        env_file if env_file is not None else os.environ.get(ENV_FILE_VAR, DEFAULT_ENV_FILE)
    )
    try:
        return Settings(_env_file=path)  # type: ignore[call-arg]
    except ValidationError as exc:
        raise ConfigError(_explain(exc, path)) from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings, loaded once."""
    return load_settings()
