"""Refresh final broker daily OI for the dashboard's recorded futures contracts."""
from __future__ import annotations

import argparse
import logging
import os
from datetime import date, datetime, time, timedelta

from dotenv import load_dotenv
from sqlalchemy import select

from api.upstox_client import UpstoxClient, UpstoxError
from database.connection import create_schema, session_scope
from database.models import FuturesSnapshot
from services.closing_oi import latest_publishable_day, refresh_daily_closes
from services.market_session import IST

LOG = logging.getLogger("collector.closing_oi")


def sync_all_closing_oi(client):
    from sync_option_closing_oi import sync_option_closing_oi
    from services.market_calendar import refresh_market_calendar
    refresh_market_calendar(client)
    return dict(futures=sync_closing_oi(client), options=sync_option_closing_oi(client))


def sync_closing_oi(client, *, from_date: date | None = None, to_date: date | None = None, symbol: str | None = None) -> dict:
    last_day = min(to_date or latest_publishable_day(), latest_publishable_day())
    first_day = from_date or last_day - timedelta(days=20)
    if first_day > last_day:
        raise ValueError("from_date must be on or before the latest publishable day")
    with session_scope() as session:
        query = select(FuturesSnapshot.instrument_key, FuturesSnapshot.expiry, FuturesSnapshot.symbol, FuturesSnapshot.lot_size).where(
            FuturesSnapshot.timestamp >= datetime.combine(first_day, time.min, tzinfo=IST),
            FuturesSnapshot.timestamp < datetime.combine(last_day + timedelta(days=2), time.min, tzinfo=IST),
        )
        if symbol:
            query = query.where(FuturesSnapshot.symbol == symbol)
        metadata = list(session.execute(query.distinct()))
    contracts = {}
    for key, expiry, stored_symbol, lot_size in metadata:
        identity = (key, expiry)
        if identity not in contracts or lot_size is not None:
            contracts[identity] = dict(instrument_key=key, expiry=expiry, symbol=stored_symbol, lot_size=lot_size)
    rows = failures = 0
    for key, expiry in contracts:
        try:
            with session_scope() as session:
                rows += refresh_daily_closes(session, client, key, first_day, last_day, expiry)
        except UpstoxError as exc:
            failures += 1
            LOG.warning("Daily closing OI refresh failed for %s expiry=%s: %s", key, expiry, exc)
    result = dict(contracts=len(contracts), daily_records=rows, failures=failures,
                  from_date=first_day.isoformat(), to_date=last_day.isoformat())
    LOG.info("Closing OI sync: %s", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-date", type=date.fromisoformat)
    parser.add_argument("--to-date", type=date.fromisoformat)
    parser.add_argument("--symbol")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    load_dotenv()
    create_schema()
    result = sync_closing_oi(UpstoxClient(os.environ["UPSTOX_ACCESS_TOKEN"]),
                             from_date=args.from_date, to_date=args.to_date, symbol=args.symbol)
    return 1 if result["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
