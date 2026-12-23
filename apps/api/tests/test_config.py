"""FR-15: configuration comes from environment variables and secrets stay hidden."""

import pytest
from pydantic import ValidationError

from paynudge.api.app import create_app
from paynudge.config import Settings


def test_database_password_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    with pytest.raises(ValidationError, match="db_password"):
        Settings()  # type: ignore[call-arg]


def test_short_jwt_secret_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "too-short")
    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings()  # type: ignore[call-arg]


def test_settings_are_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_PASSWORD", "example-only")
    monkeypatch.setenv("DB_HOST", "db.internal")
    monkeypatch.setenv("METRICS_PORT", "9999")
    settings = Settings()  # type: ignore[call-arg]
    assert settings.db_host == "db.internal"
    assert settings.metrics_port == 9999


def test_secrets_do_not_appear_in_repr_or_rendered_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_PASSWORD", "example-only")
    monkeypatch.setenv("REDIS_PASSWORD", "example-only-too")
    settings = Settings()  # type: ignore[call-arg]
    assert "example-only" not in repr(settings)
    assert "example-only" not in settings.database_url.render_as_string(hide_password=True)
    assert settings.database_url.password == "example-only"


def test_production_api_refuses_to_start_without_a_support_contact(settings: Settings) -> None:
    production = settings.model_copy(update={"app_env": "prod", "support_email": ""})
    with pytest.raises(RuntimeError, match="SUPPORT_EMAIL"):
        create_app(production)


def test_production_api_shows_the_support_contact(settings: Settings) -> None:
    production = settings.model_copy(
        update={"app_env": "prod", "support_email": "support@example.com"}
    )
    assert create_app(production).openapi()["info"]["contact"] == {"email": "support@example.com"}
