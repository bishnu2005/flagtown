"""LLM access (B11). Phase 1 ships only the doctor's ping. Phase 4 adds the async client,
retries, rate limiting and JSON mode.
"""

from __future__ import annotations

import httpx

from flagtown.config import Settings
from flagtown.core.errors import ConfigError

PRESET_BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://localhost:11434/v1",
}


def list_models(settings: Settings, *, timeout: float = 15) -> list[str]:
    """Ids from the provider's OpenAI-compatible `GET /models`. Proves the key works."""
    if settings.llm_provider == "mock":
        return ["mock"]
    headers = {}
    if settings.llm_api_key is not None:
        headers["Authorization"] = f"Bearer {settings.llm_api_key.get_secret_value()}"
    elif settings.llm_provider != "ollama":
        raise ConfigError(f"LLM_API_KEY is not set for {settings.llm_provider} (MT-11).")
    response = httpx.get(
        f"{settings.llm_base_url.rstrip('/')}/models", headers=headers, timeout=timeout
    )
    response.raise_for_status()
    return sorted(str(model["id"]) for model in response.json().get("data", []))
