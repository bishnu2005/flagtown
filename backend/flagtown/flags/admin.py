"""Flagsmith Admin (Management) API client, used by `doctor`, `provision` and later the Mayor.

Verified (D-012):
- Auth header `Authorization: Api-Key <organisation API key>`, from the docs at
  management-api/authentication. Base URL `https://api.flagsmith.com/`.
- Routes, from Flagsmith's own source: `environments/?project=`,
  `projects/<id>/features/`, `projects/<id>/segments/`, and, per environment (by its
  client-side key), `experiment-metrics/`, `experiments/` (+ `start`, `complete`,
  `exposures`, `results` actions) and `warehouse-connections/`.
Reads go through httpx here. Writes go through the Flagsmith CLI (flags/cli_runner.py).
"""

from __future__ import annotations

from typing import Any

import httpx

from flagtown.config import Settings
from flagtown.core.errors import ConfigError

SAAS_ADMIN_URL = "https://api.flagsmith.com"


def admin_base_url(settings: Settings) -> str:
    """The Admin API host: SaaS by default, or the host from FLAGSMITH_API_URL when self-hosting."""
    if not settings.flagsmith_api_url:
        return SAAS_ADMIN_URL
    url = settings.flagsmith_api_url.rstrip("/")
    return url.removesuffix("/api/v1")


def _items(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict) and "results" in data:
        return list(data["results"])
    return list(data) if isinstance(data, list) else []


class AdminApi:
    def __init__(self, settings: Settings, *, client: httpx.Client | None = None) -> None:
        if settings.flagsmith_admin_api_key is None:
            raise ConfigError(
                "FLAGSMITH_ADMIN_API_KEY is not set. Create one under Organisation Settings → "
                "API Access (MT-05) and add it to .env."
            )
        if settings.flagsmith_project_id is None:
            raise ConfigError(
                "FLAGSMITH_PROJECT_ID is not set (MT-05): it's the number in the project URL."
            )
        self.project_id = settings.flagsmith_project_id
        self._http = client or httpx.Client(
            base_url=admin_base_url(settings),
            headers={
                "Authorization": f"Api-Key {settings.flagsmith_admin_api_key.get_secret_value()}",
                "Accept": "application/json",
            },
            timeout=20,
        )

    def get(self, path: str, **params: Any) -> Any:
        response = self._http.get(path, params=params or None)
        response.raise_for_status()
        return response.json()

    def project(self) -> dict[str, Any]:
        return self.get(f"/api/v1/projects/{self.project_id}/")

    def environments(self) -> list[dict[str, Any]]:
        return _items(self.get("/api/v1/environments/", project=self.project_id))

    def environment_key(self, name: str) -> str | None:
        """The client-side key of the environment called `name` (case-insensitive)."""
        for env in self.environments():
            if str(env.get("name", "")).lower() == name.lower():
                return env.get("api_key")
        return None

    def features(self) -> list[dict[str, Any]]:
        return _items(self.get(f"/api/v1/projects/{self.project_id}/features/", page_size=100))

    def segments(self) -> list[dict[str, Any]]:
        return _items(self.get(f"/api/v1/projects/{self.project_id}/segments/", page_size=100))

    def metrics(self, env_key: str) -> list[dict[str, Any]]:
        return _items(self.get(f"/api/v1/environments/{env_key}/experiment-metrics/"))

    def experiments(self, env_key: str) -> list[dict[str, Any]]:
        return _items(self.get(f"/api/v1/environments/{env_key}/experiments/"))

    def warehouse_connections(self, env_key: str) -> list[dict[str, Any]]:
        return _items(self.get(f"/api/v1/environments/{env_key}/warehouse-connections/"))

    def close(self) -> None:
        self._http.close()
