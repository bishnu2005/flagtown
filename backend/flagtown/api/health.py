"""GET /api/health: liveness, plus which keys are configured (never the keys themselves)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from flagtown import __version__, git_sha
from flagtown.config import FLAGSMITH_ENVS, Settings

router = APIRouter(prefix="/api", tags=["health"])

KeyStatus = Literal["configured", "not_configured"]


class FlagsmithKeys(BaseModel):
    development: KeyStatus
    production: KeyStatus
    calibration: KeyStatus


class LlmStatus(BaseModel):
    provider: str
    model: str | None
    configured: bool


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    git_sha: str
    flagsmith: FlagsmithKeys
    llm: LlmStatus


@router.get("/health", response_model=HealthResponse, summary="Liveness and configuration status")
def get_health(request: Request) -> HealthResponse:
    settings: Settings = request.app.state.settings
    keys = {
        env: ("configured" if settings.flagsmith_env_key(env) else "not_configured")
        for env in FLAGSMITH_ENVS
    }
    return HealthResponse(
        status="ok",
        version=__version__,
        git_sha=git_sha(),
        flagsmith=FlagsmithKeys(**keys),
        llm=LlmStatus(
            provider=settings.llm_provider,
            model=settings.llm_model,
            configured=settings.llm_configured,
        ),
    )
