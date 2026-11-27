"""FastAPI application factory (B13). `make dev` serves it with uvicorn's `--factory` mode."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from flagtown import __version__, git_sha
from flagtown.api import health
from flagtown.config import Settings, get_settings
from flagtown.core.errors import install_error_handlers
from flagtown.flags.gateway import GatewayFactory, GatewayRegistry
from flagtown.logging import configure_logging

log = structlog.get_logger("flagtown.main")


def create_app(
    settings: Settings | None = None, *, gateway_factory: GatewayFactory | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)
    gateways = GatewayRegistry(settings, factory=gateway_factory)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        log.info(
            "flagtown.startup",
            version=__version__,
            git_sha=git_sha(),
            app_env=settings.app_env,
            host=settings.api_host,
            port=settings.api_port,
        )
        yield
        # B8: flush and close every Flagsmith client before the process exits, so no buffered
        # exposure or conversion event is lost.
        await gateways.close_all()
        log.info("flagtown.shutdown_complete")

    app = FastAPI(title="FlagTown API", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.gateways = gateways
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    app.include_router(health.router)
    return app
