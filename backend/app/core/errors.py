"""Consistent JSON error responses.

Every error body has the shape ``{"error": {"code": ..., "message": ...}}``.
Unexpected exceptions are logged with their stack trace on the server, but the
client only receives a generic message.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """An expected, client-facing error with a stable code.

    ``message`` and ``details`` are sent to the client, so they must never
    contain private data (solutions, stack traces, connection details).
    """

    def __init__(self, status_code: int, code: str, message: str, details=None,
                 headers: dict[str, str] | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def _error(status_code: int, code: str, message: str, details=None,
           headers: dict[str, str] | None = None) -> JSONResponse:
    body: dict = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return JSONResponse(status_code=status_code, content=body, headers=headers)


async def app_error_handler(request: Request, exc: AppError):
    return _error(exc.status_code, exc.code, exc.message, exc.details, exc.headers)


async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return _error(exc.status_code, code, message)


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    details = [
        {"loc": list(err.get("loc", [])), "msg": err.get("msg", ""), "type": err.get("type", "")}
        for err in exc.errors()
    ]
    return _error(
        422,
        "validation_error",
        "The request was not valid.",
        details,
    )


async def database_error_handler(request: Request, exc: DBAPIError):
    # Connection problems are expected operational failures: answer 503 and
    # keep the driver's message (hosts, users, SQL) in the server log only.
    if isinstance(exc, OperationalError):
        logger.warning("Database unavailable on %s %s: %s", request.method, request.url.path, type(exc).__name__)
        return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "database_unavailable",
                      "The database is temporarily unavailable. Please try again shortly.")
    logger.exception("Database error on %s %s", request.method, request.url.path)
    return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, "internal_error", "An unexpected error occurred.")


async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return _error(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "internal_error",
        "An unexpected error occurred.",
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(DBAPIError, database_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
