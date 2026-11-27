"""Error types, and the B13 error envelope: `{"error": {"code": "...", "message": "..."}}`."""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = structlog.get_logger("flagtown.errors")


class FlagTownError(Exception):
    """Base class for errors we raise on purpose. `code` and `status_code` go into the envelope."""

    code = "flagtown_error"
    status_code = 500

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code


class ConfigError(FlagTownError):
    """Settings are missing or invalid. The message says exactly which keys and how to fix them."""

    code = "config_error"


class IntegrityError(FlagTownError):
    """An experiment-integrity rule would be broken (A6), e.g. the mock LLM against Production."""

    code = "integrity_error"
    status_code = 403


_HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "validation_error",
    429: "rate_limited",
}


def error_body(code: str, message: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message}}


def install_error_handlers(app: FastAPI) -> None:
    """Route every error through the B13 envelope, so clients only ever parse one shape."""

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(exc.status_code, f"http_{exc.status_code}")
        return JSONResponse(
            error_body(code, str(exc.detail)),
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}" for err in exc.errors()
        )
        return JSONResponse(error_body("validation_error", problems), status_code=422)

    @app.exception_handler(FlagTownError)
    async def flagtown_error(_request: Request, exc: FlagTownError) -> JSONResponse:
        return JSONResponse(error_body(exc.code, str(exc)), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        log.exception("api.unhandled_error", path=request.url.path)
        return JSONResponse(
            error_body("internal_error", "Unexpected server error; see the server log."),
            status_code=500,
        )
