"""Signed JSON Web Tokens (FR-01).

- Access token: 15 minutes, sent as ``Authorization: Bearer <token>`` on every API call.
- Refresh token: 7 days, used only on ``POST /v1/auth/refresh`` to get a new access token.

Both are stateless (nothing is stored on the server), so a refresh token cannot be revoked
before it expires. See docs/adr/0006-stateless-refresh-tokens.md.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt

from paynudge.config import Settings

ALGORITHM = "HS256"
ISSUER = "paynudge"
TokenType = Literal["access", "refresh"]


class InvalidTokenError(Exception):
    """The token is malformed, has a bad signature, has expired, or is of the wrong type."""


def token_lifetime(settings: Settings, token_type: TokenType) -> timedelta:
    if token_type == "access":  # noqa: S105  # a token type, not a password
        return timedelta(minutes=settings.access_token_minutes)
    return timedelta(days=settings.refresh_token_days)


def issue_token(
    settings: Settings, user_id: uuid.UUID, token_type: TokenType, now: datetime | None = None
) -> str:
    issued_at = now or datetime.now(UTC)
    payload = {
        "iss": ISSUER,
        "sub": str(user_id),
        "type": token_type,
        "iat": issued_at,
        "exp": issued_at + token_lifetime(settings, token_type),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM)


def decode_token(settings: Settings, token: str, expected_type: TokenType) -> uuid.UUID:
    """Return the user id from a valid token of the expected type, or raise InvalidTokenError."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            # A fixed list: a token claiming "alg": "none" or another algorithm is rejected.
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": ["iss", "sub", "type", "iat", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError from exc
    if claims["type"] != expected_type:
        raise InvalidTokenError
    try:
        return uuid.UUID(claims["sub"])
    except ValueError as exc:
        raise InvalidTokenError from exc
