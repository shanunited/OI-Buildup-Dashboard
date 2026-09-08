from __future__ import annotations

from sqlalchemy import text

from database.connection import get_engine


def ensure_daily_change_columns() -> None:
    statements = [
        "ALTER TABLE futures_snapshots ADD COLUMN IF NOT EXISTS futures_daily_change_oi BIGINT",
        "ALTER TABLE futures_snapshots ADD COLUMN IF NOT EXISTS spot_volume BIGINT",
        "ALTER TABLE option_snapshots ADD COLUMN IF NOT EXISTS daily_change_oi BIGINT",
        "ALTER TABLE futures_snapshots ADD COLUMN IF NOT EXISTS data_source VARCHAR(20) NOT NULL DEFAULT 'LIVE'",
        "ALTER TABLE option_snapshots ADD COLUMN IF NOT EXISTS data_source VARCHAR(20) NOT NULL DEFAULT 'LIVE'",
    ]
    with get_engine().begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
