"""Application settings.

All configuration comes from environment variables (FR-15). Nothing is read from a file, and
secrets are held as ``SecretStr`` so they never appear in a ``repr`` or a log line.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    app_env: Literal["local", "test", "prod"] = "local"
    service_name: str = "api"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    db_host: str = "postgres"
    db_port: int = 5432
    db_name: str = "paynudge"
    db_user: str = "paynudge"
    db_password: SecretStr

    redis_host: str = "redis"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: SecretStr | None = None

    # /metrics is served on its own port, which is never published or proxied (FR-13).
    metrics_enabled: bool = True
    metrics_port: int = 9100

    # How long /readyz waits for each dependency before reporting it as down.
    readiness_timeout_seconds: float = 2.0

    # Authentication (FR-01). The signing key must be long and random; `make env` generates one.
    jwt_secret: SecretStr = Field(min_length=32)
    access_token_minutes: int = 15
    refresh_token_days: int = 7

    # Rate limits for authentication endpoints (SEC-13): at most N attempts per window.
    login_failures_per_account: int = 5  # failed logins per (client IP, email)
    login_failures_per_ip: int = 20  # failed logins per client IP, any email
    login_window_seconds: int = 60
    registrations_per_ip: int = 10
    registration_window_seconds: int = 600

    # Email delivery (FR-14): "smtp" sends to Mailpit locally; "ses" uses the Amazon SES API with
    # the EC2 instance role, so no email password exists anywhere (ADR 0008).
    email_backend: Literal["smtp", "ses"] = "smtp"
    email_from: str = "PayNudge <no-reply@paynudge.localhost>"
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    email_timeout_seconds: float = 10.0
    aws_region: str = "ap-southeast-1"

    # Base address of the web app; the client's public link is {public_base_url}/i/{token}.
    public_base_url: str = Field(default="http://localhost:3000", pattern=r"^https?://[^/\s]+$")

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # required fields come from the environment
