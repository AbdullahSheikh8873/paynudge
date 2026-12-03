"""Alembic environment: connection settings come from environment variables only."""

from alembic import context

from paynudge.config import get_settings
from paynudge.db import build_engine
from paynudge.logs import configure_logging
from paynudge.models import Base

config = context.config
target_metadata = Base.metadata
settings = get_settings()

# Tests run Alembic in-process and keep their own logging set-up.
if config.attributes.get("configure_logging", True):
    configure_logging("migrations", settings.log_level)


def run_migrations_offline() -> None:
    """Render SQL to stdout without a database connection (``alembic upgrade --sql``)."""
    context.configure(
        url=settings.database_url.render_as_string(hide_password=True),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = build_engine(settings)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
