"""Flagsmith Admin (Management) API client, used by `doctor`, `provision` and later the Mayor.

Verified (D-012):
- Auth header `Authorization: Api-Key <organisation API key>`, from the docs at
  management-api/authentication. Base URL `https://api.flagsmith.com/`.
- Routes, from Flagsmith's own source: `environments/?project=`,
  `projects/<id>/features/`, `projects/<id>/segments/`, and, per environment (by its
  client-side key), `experiment-metrics/`, `experiments/` (+ `start`, `complete`,
  `exposures`, `results` actions) and `warehouse-connections/`.
Reads go through httpx here. Writes go through the Flagsmith CLI (flags/cli_runner.py). The one
exception is `set_feature_enabled`, the Mayor executor's verified fallback for when the CLI
fails (D-026).
"""

from __future__ import annotations

from typing import Any

import httpx

from flagtown.config import Settings
from flagtown.core.errors import ConfigError, FlagTownError
from flagtown.core.redact import mask_secrets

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

    def _write(self, method: str, path: str, body: dict[str, Any]) -> Any:
        response = self._http.request(method, path, json=body)
        if response.status_code >= 400:
            raise FlagTownError(
                f"Flagsmith Admin API {method} {path} → {response.status_code}: "
                f"{mask_secrets(response.text[:300])}",
                code="flagsmith_api_error",
                status_code=502,
            )
        return response.json() if response.content else None

    def set_feature_enabled(self, env_key: str, feature_name: str, enabled: bool) -> str:
        """Turn a feature's environment default on or off. Returns what was called.

        Verified on 2026-11-27 against Development (D-026):
        - With v2 feature versioning, which this project's environments use, a change is a new
          version: `POST /api/v1/environments/<env id>/features/<feature id>/versions/` with
          `publish_immediately` and `feature_states_to_update`. The environment default is
          `feature_segment: null`, and its `feature_state_value` is copied from the live version,
          so the value stays the same.
        - Without versioning: `PATCH /api/v1/environments/<client key>/featurestates/<id>/`.
        """
        env = self.get(f"/api/v1/environments/{env_key}/")
        feature = next((f for f in self.features() if f.get("name") == feature_name), None)
        if feature is None:
            raise ConfigError(f"No feature {feature_name!r} in project {self.project_id}.")
        if env.get("use_v2_feature_versioning"):
            base = f"/api/v1/environments/{env['id']}/features/{feature['id']}/versions/"
            versions = [v for v in _items(self.get(base)) if v.get("is_live")]
            if not versions:
                raise FlagTownError(f"{feature_name} has no live version to update.")
            live = max(versions, key=lambda v: v.get("live_from") or "")
            states = _items(self.get(f"{base}{live['uuid']}/featurestates/"))
            default = next((fs for fs in states if fs.get("feature_segment") is None), None)
            if default is None:
                raise FlagTownError(f"{feature_name} has no environment default state.")
            body = {
                "publish_immediately": True,
                "feature_states_to_update": [
                    {
                        "feature_segment": None,
                        "enabled": enabled,
                        "feature_state_value": default.get("feature_state_value"),
                    }
                ],
            }
            self._write("POST", base, body)
            return f"POST {base} (publish_immediately, enabled={str(enabled).lower()})"
        states = _items(
            self.get(f"/api/v1/environments/{env_key}/featurestates/", feature=feature["id"])
        )
        if not states:
            raise FlagTownError(f"{feature_name} has no environment default state.")
        path = f"/api/v1/environments/{env_key}/featurestates/{states[0]['id']}/"
        self._write("PATCH", path, {"enabled": enabled})
        return f"PATCH {path} (enabled={str(enabled).lower()})"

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
