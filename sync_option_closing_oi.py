"""Refresh closing OI for CE and PE in batches by underlying, expiry and date."""
import argparse
import logging
import os
from datetime import date, datetime, time, timedelta

from dotenv import load_dotenv
from sqlalchemy import select

from api.upstox_client import UpstoxClient, UpstoxError
from database.connection import session_scope, create_schema
from database.models import OptionSnapshot
from services.market_session import IST
from services.market_calendar import refresh_market_calendar, previous_trading_day, trading_day_info
from services.closing_oi import latest_publishable_day
from services.option_closing_oi import refresh_option_closes

LOG = logging.getLogger("collector.option_closing_oi")


def sync_option_closing_oi(client, *, from_date=None, to_date=None, symbol=None):
    refresh_market_calendar(client)
    last_day = min(to_date or latest_publishable_day(), latest_publishable_day())
    first_day = from_date or previous_trading_day(last_day)
    if first_day > last_day:
        raise ValueError("from_date must be on or before the latest publishable session")
    days = [first_day + timedelta(days=offset) for offset in range((last_day - first_day).days + 1)
            if trading_day_info(first_day + timedelta(days=offset))["is_trading_day"]]
    with session_scope() as session:
        query = select(OptionSnapshot.underlying_instrument_key, OptionSnapshot.expiry,
                       OptionSnapshot.option_instrument_key, OptionSnapshot.strike_price, OptionSnapshot.option_type).where(
            OptionSnapshot.timestamp >= datetime.combine(first_day, time.min, tzinfo=IST),
            OptionSnapshot.timestamp < datetime.combine(last_day + timedelta(days=2), time.min, tzinfo=IST))
        if symbol:
            query = query.where(OptionSnapshot.symbol == symbol)
        rows = session.execute(query.distinct()).all()
    groups = {}
    for underlying, expiry, key, strike, side in rows:
        groups.setdefault((underlying, expiry), {})[key] = dict(instrument_key=key, strike_price=strike, option_type=side)
    records = failures = requests = 0
    for (underlying, expiry), contracts in groups.items():
        for day in days:
            if day > expiry:
                continue
            try:
                with session_scope() as session:
                    records += refresh_option_closes(session, client, underlying, expiry, day, list(contracts.values()))
                requests += 1
            except UpstoxError as exc:
                failures += 1
                LOG.warning("Option close sync failed: %s %s %s: %s", underlying, expiry, day, exc)
        if requests and requests % 100 < len(days):
            LOG.info("Option sync progress: groups=%d/%d daily_records=%d failures=%d", requests // max(1, len(days)), len(groups), records, failures)
    result = dict(contracts=len({row[2] for row in rows}), groups=len(groups), daily_records=records,
                  failures=failures, from_date=first_day.isoformat(), to_date=last_day.isoformat())
    LOG.info("Option closing OI sync: %s", result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-date", type=date.fromisoformat)
    parser.add_argument("--to-date", type=date.fromisoformat)
    parser.add_argument("--symbol")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    load_dotenv()
    create_schema()
    result=sync_option_closing_oi(UpstoxClient(os.environ["UPSTOX_ACCESS_TOKEN"]), **vars(args))
    return 1 if result["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
