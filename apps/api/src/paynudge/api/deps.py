"""Shared FastAPI dependencies: settings, the email sender, the current user and client address."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from paynudge.auth.tokens import InvalidTokenError, decode_token
from paynudge.config import Settings
from paynudge.db import get_session
from paynudge.mailer import EmailSender
from paynudge.models import User

_bearer = HTTPBearer(auto_error=False, description="Access token from POST /v1/auth/login")


def get_app_settings(request: Request) -> Settings:
    """The settings the app was created with (tests create apps with their own settings)."""
    return request.app.state.settings


AppSettings = Annotated[Settings, Depends(get_app_settings)]
DbSession = Annotated[Session, Depends(get_session)]


def get_email_sender(request: Request) -> EmailSender:
    """The sender built from EMAIL_BACKEND when the app was created (tests replace it)."""
    return request.app.state.email_sender


Mailer = Annotated[EmailSender, Depends(get_email_sender)]


def unauthorized(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: DbSession,
    settings: AppSettings,
) -> User:
    if credentials is None:
        raise unauthorized()
    try:
        user_id = decode_token(settings, credentials.credentials, "access")
    except InvalidTokenError:
        raise unauthorized() from None
    user = session.get(User, user_id)
    if user is None:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def client_ip(request: Request) -> str:
    """The address the rate limits count (SEC-13).

    Behind a trusted proxy (``TRUSTED_PROXY_IPS``) this is the browser's address from
    ``X-Forwarded-For``; from anyone else it is the address of the connection (ADR 0013).
    """
    return request.client.host if request.client else "unknown"
