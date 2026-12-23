from __future__ import annotations

from sqlalchemy import inspect, text

from database.connection import get_engine


def ensure_daily_change_columns() -> None:
    additions = {
        "instruments": {"lot_size": "INTEGER"},
        "futures_snapshots": {
            "lot_size": "INTEGER",
            "futures_daily_change_oi": "BIGINT",
            "spot_volume": "BIGINT",
            "data_source": "VARCHAR(20) NOT NULL DEFAULT 'LIVE'",
        },
        "option_snapshots": {
            "lot_size": "INTEGER",
            "daily_change_oi": "BIGINT",
            "data_source": "VARCHAR(20) NOT NULL DEFAULT 'LIVE'",
        },
    }
    with get_engine().begin() as connection:
        inspector = inspect(connection)
        for table, columns in additions.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
