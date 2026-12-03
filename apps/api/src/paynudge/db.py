"""Database engine and the declarative base for models."""

from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine, MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session

from paynudge.config import Settings, get_settings

# Predictable constraint names, so Alembic migrations can refer to them.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def build_engine(settings: Settings) -> Engine:
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        # Keep bound values (emails, hashes, tokens) out of error messages and logs.
        hide_parameters=True,
        connect_args={"connect_timeout": max(1, round(settings.readiness_timeout_seconds))},
    )


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings())


def get_session(engine: Annotated[Engine, Depends(get_engine)]) -> Iterator[Session]:
    """One session per request. Endpoints commit explicitly; anything uncommitted is rolled back."""
    with Session(engine, expire_on_commit=False) as session:
        yield session
