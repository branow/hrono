"""The one exception-handling layer: map any domain error, log, never leak.

Registered in ``create_app``. An ``AppError`` renders from its own metadata; any
other uncaught exception becomes a generic 500 whose body carries no internal
detail — the traceback is only logged.

FastAPI's own request-validation failures come through here too. Body
validation raises our ``Invalid`` from inside the registry engine, but a bad
QUERY PARAMETER would escape as FastAPI's raw ``{"detail": [...]}``, leaving a
client to parse two shapes depending on which part of the request was wrong.
One envelope, whatever failed.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from hrono.errors import (
    AppError,
    DomainError,
    Invalid,
    Unavailable,
    as_app_error,
    envelope,
)

_logger = logging.getLogger("hrono")

_INTERNAL = {
    "error": {
        "code": "internal-error",
        "message": "internal error",
        "details": None,
    }
}


def install(app: FastAPI) -> None:
    """Register the AppError, DomainError and catch-all handlers on the app."""
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(DomainError, _handle_domain_error)
    app.add_exception_handler(RequestValidationError, _handle_request_invalid)
    app.add_exception_handler(Exception, _handle_unexpected)


def _handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    error = exc if isinstance(exc, AppError) else AppError("internal error")
    # a wait the server expects (model loading, database busy) is no fault
    if error.status_code >= 500 and not isinstance(error, Unavailable):
        _logger.error("%s", error.code, exc_info=error)
    else:
        _logger.warning("%s: %s", error.code, error.message)
    return JSONResponse(
        status_code=error.status_code,
        content=envelope(error),
        headers=error.headers,
    )


def _handle_domain_error(request: Request, exc: Exception) -> JSONResponse:
    """Render a domain failure with the code its own class declares.

    Through ``as_app_error``, the same conversion the JOB door uses — so `hrono
    jobs get` and an HTTP call describe one failure the same way, rather than
    the same `EmbedError` reading as `embed-error` in a job record and
    `internal-error` over HTTP.

    The status stays 500: this gives the failure back its NAME, not a new
    place in the HTTP status space. Without it an operator whose server has no
    embedding model is told "internal error" while the log underneath says "no
    embedding model available" — the one line that tells them what to do.
    """
    return _handle_app_error(request, as_app_error(exc))


def _handle_request_invalid(request: Request, exc: Exception) -> JSONResponse:
    """Render FastAPI's validation failure in the app's envelope."""
    errors = exc.errors() if isinstance(exc, RequestValidationError) else []
    invalid = Invalid(
        "invalid request",
        details={
            "errors": [
                {"loc": list(e.get("loc", ())), "msg": e.get("msg", "")}
                for e in errors
            ]
        },
    )
    _logger.warning("%s: %s", invalid.code, invalid.message)
    return JSONResponse(
        status_code=invalid.status_code, content=envelope(invalid)
    )


def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    _logger.error("internal-error", exc_info=exc)
    return JSONResponse(status_code=500, content=_INTERNAL)
