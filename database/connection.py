from __future__ import annotations

import os
from collections.abc import Generator
from contextlib import contextmanager
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker


class DatabaseConfigurationError(RuntimeError):
    """Raised when PostgreSQL connection settings are missing or invalid."""


@lru_cache(maxsize=1)
def get_database_url() -> str:
    load_dotenv()
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise DatabaseConfigurationError("DATABASE_URL must point to PostgreSQL.")
    try:
        parsed = make_url(database_url)
    except Exception as exc:
        raise DatabaseConfigurationError("DATABASE_URL is not a valid SQLAlchemy URL.") from exc
    if parsed.drivername != "postgresql+psycopg2" or not parsed.database:
        raise DatabaseConfigurationError("DATABASE_URL must use postgresql+psycopg2 and name a database.")
    return database_url


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return create_engine(
        get_database_url(),
        pool_pre_ping=True,
        future=True,
    )


def create_schema() -> None:
    from database.models import Base

    Base.metadata.create_all(get_engine())
    from database.migrations import ensure_daily_change_columns

    ensure_daily_change_columns()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    factory = sessionmaker(bind=get_engine(), expire_on_commit=False, future=True)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
