from __future__ import annotations

import os
from collections.abc import Generator
from contextlib import contextmanager
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import Engine, URL, create_engine
from sqlalchemy.orm import Session, sessionmaker


class DatabaseConfigurationError(RuntimeError):
    """Raised when PostgreSQL has not been configured."""


@lru_cache(maxsize=1)
def get_database_url() -> str | URL:
    load_dotenv()
    split_values = {
        key: os.getenv(key, "").strip()
        for key in ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD")
    }
    if all(split_values.values()):
        try:
            port = int(split_values["DB_PORT"])
        except ValueError as exc:
            raise DatabaseConfigurationError("DB_PORT must be a number.") from exc
        return URL.create(
            drivername="postgresql+psycopg2",
            username=split_values["DB_USER"],
            password=split_values["DB_PASSWORD"],
            host=split_values["DB_HOST"],
            port=port,
            database=split_values["DB_NAME"],
        )

    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise DatabaseConfigurationError(
            "Database settings are missing. Configure either DATABASE_URL or all "
            "of DB_HOST, DB_PORT, DB_NAME, DB_USER, and DB_PASSWORD in .env."
        )
    if not url.startswith("postgresql+psycopg2://"):
        raise DatabaseConfigurationError(
            "DATABASE_URL must use PostgreSQL with the psycopg2 driver "
            "(postgresql+psycopg2://...)."
        )
    return url


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return create_engine(
        get_database_url(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        future=True,
    )


def create_schema() -> None:
    from database.models import Base
    from database.migrations import ensure_daily_change_columns

    Base.metadata.create_all(get_engine())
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
