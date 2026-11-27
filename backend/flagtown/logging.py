"""Structured logging (structlog) for the whole backend, with secret masking (A5).

Both structlog loggers and stdlib loggers (uvicorn, the Flagsmith SDK, httpx) go through one
formatter, so every line is consistent and key-shaped strings are masked before printing.
Development prints readable console lines; production prints JSON.
"""

from __future__ import annotations

import logging
import sys
from typing import TYPE_CHECKING, Any

import structlog

from flagtown.core.redact import mask_secrets

if TYPE_CHECKING:
    from flagtown.config import Settings


def _mask_processor(_logger: Any, _method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    for key, value in event_dict.items():
        if isinstance(value, str):
            event_dict[key] = mask_secrets(value)
    return event_dict


def _friendly_logger_name(_logger: Any, _method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    # Uvicorn names its general logger "uvicorn.error" for historical reasons, even for info
    # lines like "Application startup complete". Show it as plain "uvicorn" so nobody reads
    # an info line as an error.
    if event_dict.get("logger") == "uvicorn.error":
        event_dict["logger"] = "uvicorn"
    return event_dict


def configure_logging(settings: Settings | None = None, *, level: str = "INFO") -> None:
    app_env = settings.app_env if settings is not None else "development"
    shared: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        _friendly_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.stdlib.PositionalArgumentsFormatter(),
    ]
    renderer: Any = (
        structlog.processors.JSONRenderer()
        if app_env == "production"
        else structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())
    )
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.format_exc_info,
            _mask_processor,
            renderer,
        ],
    )
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    # The reloader's file watcher reports every raw change (even cache files it then ignores).
    logging.getLogger("watchfiles").setLevel(logging.WARNING)
    # B8: the Flagsmith SDK skips invalid events silently, so show its debug logs in development.
    logging.getLogger("flagsmith").setLevel(logging.DEBUG if app_env == "development" else level)

    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
