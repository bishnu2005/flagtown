"""FastAPI application factory (B13). `make dev` serves it with uvicorn's `--factory` mode."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from flagtown import __version__, git_sha
from flagtown.api import citizens, health, mayor, runs, samples, stall, world, ws
from flagtown.config import Settings, get_settings
from flagtown.core.errors import install_error_handlers
from flagtown.core.events import EventBus
from flagtown.flags.gateway import GatewayFactory, GatewayRegistry
from flagtown.flags.world import WorldService
from flagtown.logging import configure_logging
from flagtown.mayor.service import MayorService
from flagtown.personas.generator import load_personas
from flagtown.sim.runner import RunManager
from flagtown.store.db import make_engine
from flagtown.store.repo import Repo

log = structlog.get_logger("flagtown.main")
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app(
    settings: Settings | None = None,
    *,
    gateway_factory: GatewayFactory | None = None,
    frontend_dir: Path | None = FRONTEND_DIST,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)
    gateways = GatewayRegistry(settings, factory=gateway_factory)
    repo = Repo(make_engine(settings.database_url))  # B18: tables are created here, on startup
    run_manager = RunManager(settings, repo=repo, bus=EventBus(), gateways=gateways)
    world_service = WorldService(gateways, settings.world_poll_interval_s, run_manager.world_poller)
    mayor_service = MayorService(settings, repo, run_manager, run_manager.llm)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        repo.upsert_citizens(load_personas())
        log.info(
            "flagtown.startup",
            version=__version__,
            git_sha=git_sha(),
            app_env=settings.app_env,
            host=settings.api_host,
            port=settings.api_port,
        )
        yield
        # Active runs stop gracefully (citizens in flight finish), then B8: flush and close every
        # Flagsmith client before the process exits, so no buffered event is lost.
        await run_manager.shutdown()
        await gateways.close_all()
        log.info("flagtown.shutdown_complete")

    app = FastAPI(title="FlagTown API", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.gateways = gateways
    app.state.repo = repo
    app.state.runs = run_manager
    app.state.world = world_service
    app.state.mayor = mayor_service
    app.state.stall_exposed = set()  # (environment, identifier) pairs exposed via /api/stall/menu
    app.state.stall_converted = set()  # visitors whose one conversion was sent (D-032)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(citizens.router)
    app.include_router(runs.router)
    app.include_router(world.router)
    app.include_router(stall.router)
    app.include_router(stall.page_router)
    app.include_router(mayor.router)
    app.include_router(samples.router)
    app.include_router(ws.router)
    if frontend_dir is not None and (frontend_dir / "index.html").is_file():
        # The built town UI (frontend/), served from the API's own origin at /town/.
        app.mount("/town", StaticFiles(directory=frontend_dir, html=True), name="town")
    return app
