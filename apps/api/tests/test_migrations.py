"""Alembic migrations apply cleanly and leave the database at the single head revision."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text

API_ROOT = Path(__file__).resolve().parents[1]


def test_migrations_reach_single_head(engine: Engine) -> None:
    heads = ScriptDirectory.from_config(Config(str(API_ROOT / "alembic.ini"))).get_heads()
    assert len(heads) == 1
    with engine.connect() as connection:
        current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert current == heads[0]


def test_models_match_migrations(engine: Engine) -> None:
    """`alembic check` fails if a model changed without a matching migration."""
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["configure_logging"] = False
    command.check(config)
