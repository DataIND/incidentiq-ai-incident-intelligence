"""Application errors and their HTTP representation (RFC 9457 problem details)."""

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.core.logging import request_id_var

logger = logging.getLogger(__name__)


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.headers = headers


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class ValidationFailedError(AppError):
    status_code = 422
    code = "validation_failed"


class AuthenticationError(AppError):
    status_code = 401
    code = "unauthenticated"

    def __init__(self, message: str = "Invalid or expired credentials") -> None:
        super().__init__(message, headers={"WWW-Authenticate": "Bearer"})


class PermissionDeniedError(AppError):
    status_code = 403
    code = "forbidden"


class PayloadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "service_unavailable"


def _problem(
    status: int, code: str, detail: str, *, headers: dict[str, str] | None = None, **extra: object
) -> JSONResponse:
    body = {"code": code, "detail": detail, "status": status, "request_id": request_id_var.get()}
    return JSONResponse(
        jsonable_encoder({**body, **extra}),
        status_code=status,
        headers=headers,
        media_type="application/problem+json",
    )


def internal_error(exc: Exception) -> JSONResponse:
    """Response for an unexpected error, which is logged but not shown to the client.

    Called by ``RequestContextMiddleware``: Starlette runs a handler registered for
    ``Exception`` outside all middleware, where the request id is no longer known.
    """
    logger.error("unhandled_exception", exc_info=exc)
    return _problem(500, "internal_error", "An unexpected error occurred")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return _problem(exc.status_code, exc.code, exc.message, headers=exc.headers)

    @app.exception_handler(HTTPException)
    async def _http_error(_: Request, exc: HTTPException) -> JSONResponse:
        headers = dict(exc.headers) if exc.headers else None
        return _problem(exc.status_code, "http_error", str(exc.detail), headers=headers)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # "input" is dropped so that passwords never come back in an error body.
        errors = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return _problem(422, "validation_failed", "Request validation failed", errors=errors)
