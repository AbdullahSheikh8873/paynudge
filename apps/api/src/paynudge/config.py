"""Application settings.

All configuration comes from environment variables (FR-15). Nothing is read from a file, and
secrets are held as ``SecretStr`` so they never appear in a ``repr`` or a log line.
"""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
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
