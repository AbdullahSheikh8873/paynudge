"""Application settings.

All configuration comes from environment variables (FR-15). Nothing is read from a file, and
secrets are held as ``SecretStr`` so they never appear in a ``repr`` or a log line.
"""

import ipaddress
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

from paynudge.heartbeat import DEFAULT_PATH as DEFAULT_HEARTBEAT_PATH


def proxy_entries(value: str) -> list[str]:
    return [entry.strip() for entry in value.split(",") if entry.strip()]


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

    # Reverse proxies whose X-Forwarded-For header is believed, as a comma-separated list of
    # addresses or networks (ADR 0013): the web container locally, Caddy too in production.
    # From any other sender the header is ignored. Empty: believe nobody.
    trusted_proxy_ips: str = ""

    # Rate limits for authentication endpoints (SEC-13): at most N attempts per window. The
    # client IP is the browser's address when the request came through a trusted proxy.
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
    # Support contact shown in the API description. The API requires it in production (api/app.py).
    support_email: str = ""

    # Reminder queue, scheduler and worker (spec Section 3.7, FR-08, FR-09, FR-11; ADR 0010).
    reminder_queue: str = "paynudge:reminders"
    scheduler_interval_seconds: int = Field(default=900, ge=1)  # FR-08: at least every 15 min
    scheduler_batch_size: int = Field(default=500, ge=1)  # reminders locked per scheduler run
    # A queued reminder not handled after this long is pushed again (a lost queue message).
    requeue_after_seconds: int = Field(default=1800, ge=60)
    reminder_max_attempts: int = Field(default=5, ge=1)  # FR-11
    # After a failed send the next try waits base, 2x base, 4x base, ... (capped at 24 hours).
    retry_base_seconds: int = Field(default=300, ge=1)
    # How long the worker blocks on BLPOP before it checks for a stop signal.
    worker_poll_seconds: int = Field(default=5, ge=1)
    # The worker and scheduler touch this file while they are healthy; the container health
    # check reads its age (paynudge/heartbeat.py). /tmp is a tmpfs: the root fs is read-only.
    heartbeat_file: str = DEFAULT_HEARTBEAT_PATH

    @field_validator("trusted_proxy_ips")
    @classmethod
    def _proxies_are_addresses(cls, value: str) -> str:
        """Refuse a typo at start-up; uvicorn would treat it as a name that never matches."""
        for entry in proxy_entries(value):
            try:
                ipaddress.ip_network(entry)  # "10.89.0.10" is the network 10.89.0.10/32
            except ValueError:
                raise ValueError(f"not an IP address or network: {entry!r}") from None
        return value

    @property
    def trusted_proxies(self) -> list[str]:
        return proxy_entries(self.trusted_proxy_ips)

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
