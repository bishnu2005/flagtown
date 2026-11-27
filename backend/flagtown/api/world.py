"""GET /api/world (B13): the festival banner and default menu language for an environment.

During a run it's the run's own poller state. Otherwise it's one read, cached for one poll
interval, so the endpoint never costs more than one Flagsmith request per interval.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel

from flagtown.config import FlagsmithEnv
from flagtown.core.errors import ConfigError, FlagTownError

router = APIRouter(prefix="/api", tags=["world"])


class BannerOut(BaseModel):
    enabled: bool
    text: str | None


class WorldResponse(BaseModel):
    environment: str
    festival_banner: BannerOut
    menu_language_default: str
    updated_at: str


@router.get("/world", response_model=WorldResponse, summary="Festival banner and default language")
async def get_world(
    request: Request, environment: Annotated[FlagsmithEnv, Query()] = "development"
) -> WorldResponse:
    try:
        state = await request.app.state.world.current(environment)
    except ConfigError as exc:
        raise FlagTownError(str(exc), code="not_configured", status_code=503) from None
    except FlagTownError:
        raise
    except Exception as exc:
        raise FlagTownError(
            f"Couldn't read {environment}'s flags from Flagsmith ({type(exc).__name__}).",
            code="flagsmith_unavailable",
            status_code=502,
        ) from None
    return WorldResponse(**state.to_json())
