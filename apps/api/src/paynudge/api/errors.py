"""Exception handlers shared by every route."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError

from paynudge.auth.rate_limit import RateLimitedError

log = logging.getLogger(__name__)


async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI echoes the rejected value ("input") by default. Drop it, so a rejected password
    # or token is never sent back or written to a proxy log.
    errors = [{k: v for k, v in error.items() if k != "input"} for error in exc.errors()]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": jsonable_encoder(errors)},
    )


async def rate_limited(_: Request, exc: RateLimitedError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": "Too many attempts. Try again later."},
        headers={"Retry-After": str(exc.retry_after)},
    )


async def redis_unavailable(_: Request, exc: RedisError) -> JSONResponse:
    # Fail closed: without Redis the rate limiter cannot work, so login is refused rather than
    # left open to unlimited guessing.
    log.error("redis unavailable", extra={"error": type(exc).__name__})
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Service temporarily unavailable"},
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error)  # type: ignore[arg-type]
    app.add_exception_handler(RateLimitedError, rate_limited)  # type: ignore[arg-type]
    app.add_exception_handler(RedisError, redis_unavailable)  # type: ignore[arg-type]
