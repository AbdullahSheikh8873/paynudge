"""Registration, login and token refresh (US-01, FR-01, SEC-13)."""

import logging
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints
from redis import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from paynudge.api.deps import AppSettings, DbSession, client_ip, unauthorized
from paynudge.auth.passwords import hash_password, needs_rehash, verify_password
from paynudge.auth.rate_limit import FixedWindowLimiter
from paynudge.auth.tokens import InvalidTokenError, decode_token, issue_token, token_lifetime
from paynudge.models import User
from paynudge.queue import get_redis

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/auth", tags=["auth"])

RedisClient = Annotated[Redis, Depends(get_redis)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr = Field(min_length=10, max_length=128)
    name: Name
    business_name: Name | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    name: str
    business_name: str | None
    created_at: datetime


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr = Field(max_length=128)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: SecretStr = Field(max_length=4096)


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105  # a token type, not a password
    expires_in: int = Field(description="Access token lifetime in seconds")


class TokenPairResponse(AccessTokenResponse):
    refresh_token: str


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserResponse)
def register(
    body: RegisterRequest,
    request: Request,
    session: DbSession,
    redis: RedisClient,
    settings: AppSettings,
) -> User:
    limiter = FixedWindowLimiter(
        redis, "register-ip", settings.registrations_per_ip, settings.registration_window_seconds
    )
    ip = client_ip(request)
    limiter.check(ip)
    limiter.hit(ip)

    user = User(
        email=body.email,
        password_hash=hash_password(body.password.get_secret_value()),
        name=body.name,
        business_name=body.business_name,
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from None
    log.info("user registered", extra={"user_id": str(user.id)})
    return user


@router.post("/login", response_model=TokenPairResponse)
def login(
    body: LoginRequest,
    request: Request,
    session: DbSession,
    redis: RedisClient,
    settings: AppSettings,
) -> TokenPairResponse:
    window = settings.login_window_seconds
    per_account = FixedWindowLimiter(
        redis, "login-account", settings.login_failures_per_account, window
    )
    per_ip = FixedWindowLimiter(redis, "login-ip", settings.login_failures_per_ip, window)
    ip, email_key = client_ip(request), body.email.casefold()
    per_account.check(ip, email_key)
    per_ip.check(ip)

    password = body.password.get_secret_value()
    user = session.scalar(select(User).where(User.email == body.email))
    password_ok = verify_password(user.password_hash if user else None, password)
    if user is None or not password_ok:
        per_account.hit(ip, email_key)
        per_ip.hit(ip)
        log.info("login failed")  # no email in the log: it is personal data
        raise unauthorized("Invalid email or password")

    per_account.reset(ip, email_key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        session.commit()
    log.info("login succeeded", extra={"user_id": str(user.id)})
    return TokenPairResponse(
        access_token=issue_token(settings, user.id, "access"),
        refresh_token=issue_token(settings, user.id, "refresh"),
        expires_in=int(token_lifetime(settings, "access").total_seconds()),
    )


@router.post("/refresh", response_model=AccessTokenResponse)
def refresh(body: RefreshRequest, session: DbSession, settings: AppSettings) -> AccessTokenResponse:
    """Exchange a refresh token for a new access token.

    The refresh token itself is not renewed, so a session ends at most ``REFRESH_TOKEN_DAYS``
    after login (ADR 0006).
    """
    try:
        user_id = decode_token(settings, body.refresh_token.get_secret_value(), "refresh")
    except InvalidTokenError:
        raise unauthorized("Invalid refresh token") from None
    if session.get(User, user_id) is None:
        raise unauthorized("Invalid refresh token")
    return AccessTokenResponse(
        access_token=issue_token(settings, user_id, "access"),
        expires_in=int(token_lifetime(settings, "access").total_seconds()),
    )
