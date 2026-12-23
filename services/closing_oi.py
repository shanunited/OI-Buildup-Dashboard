"""Broker daily closing OI, kept separate from intraday observations."""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from sqlalchemy import select

from api.upstox_client import UpstoxError
from database.models import DailyClosingOI
from services.market_session import IST, now_ist
from services.oi_units import to_lots

LOG = logging.getLogger("collector.closing_oi")
SOURCE = "UPSTOX_DAILY"
# The daily historical endpoint can lag the final market snapshot.
PUBLICATION_TIME = time(18, 30)


def whole_quantity(value) -> int | None:
    try:
        number = Decimal(str(value))
        if number.is_finite() and number >= 0 and number == number.to_integral_value():
            return int(number)
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        pass
    return None


def fetch_daily_closes(client, instrument_key: str, from_date: date, to_date: date, expiry: date | None = None) -> list[dict]:
    """Request actual daily records; never infer a close from minute candles."""
    source = SOURCE
    if expiry is not None and expiry < now_ist().date():
        expired_key = instrument_key + "|" + expiry.strftime("%d-%m-%Y")
        data = client._get(
            f"/v2/expired-instruments/historical-candle/{quote(expired_key, safe='')}/day/{min(to_date, expiry).isoformat()}/{from_date.isoformat()}", {},
        )
        candles = data.get("candles") if isinstance(data, dict) else None
        if not isinstance(candles, list):
            raise UpstoxError("The expired daily closing OI response was malformed.")
        source = "UPSTOX_EXPIRED_DAILY"
    else:
        candles = client.historical_candles(instrument_key, from_date.isoformat(), to_date.isoformat(), "days", 1)
    records = {}
    for candle in candles:
        try:
            timestamp = datetime.fromisoformat(str(candle[0]))
            if timestamp.tzinfo is None:
                continue
            local = timestamp.astimezone(IST)
            day = local.date()
            oi = whole_quantity(candle[6])
            # Daily candles are timestamped at midnight. Reject a minute-candle
            # response even if it happened to have valid OI and the right date.
            if local.time() != time.min or not from_date <= day <= to_date or oi is None:
                continue
            close = Decimal(str(candle[4])) if candle[4] is not None else None
            if close is not None and not close.is_finite():
                close = None
            records[day] = dict(instrument_key=instrument_key, trading_date=day, oi=oi,
                                close_price=close, volume=whole_quantity(candle[5]), source=source)
        except (IndexError, TypeError, ValueError, InvalidOperation):
            continue
    return [records[day] for day in sorted(records)]


def refresh_daily_closes(session, client, instrument_key: str, from_date: date, to_date: date, expiry: date | None = None) -> int:
    records = fetch_daily_closes(client, instrument_key, from_date, to_date, expiry)
    return store_closing_records(session, records)


def store_closing_records(session, records: list[dict]) -> int:
    if not records:
        return 0
    # A unique contract/date key also protects against overlapping API captures
    # and the scheduled collector. SQLite is used by isolated regression tests.
    if session.get_bind().dialect.name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    for offset in range(0, len(records), 500):
        batch = [{**record, "fetched_at": now_ist()} for record in records[offset:offset + 500]]
        statement = insert(DailyClosingOI).values(batch)
        session.execute(statement.on_conflict_do_update(
            index_elements=["instrument_key", "trading_date"],
            set_={key: statement.excluded[key] for key in ("oi", "close_price", "volume", "source", "fetched_at")},
        ))
    session.flush()
    session.expire_all()
    return len(records)


def previous_daily_close(session, instrument_key: str, trading_date: date):
    return session.scalar(select(DailyClosingOI).where(
        DailyClosingOI.instrument_key == instrument_key,
        DailyClosingOI.trading_date < trading_date,
        DailyClosingOI.trading_date >= trading_date - timedelta(days=20),
    ).order_by(DailyClosingOI.trading_date.desc()).limit(1))


def latest_publishable_day(moment: datetime | None = None) -> date:
    from services.market_calendar import trading_day_info, previous_trading_day
    local = (moment or now_ist()).astimezone(IST)
    return local.date() if local.time() >= PUBLICATION_TIME and trading_day_info(local.date())["is_trading_day"] else previous_trading_day(local.date())


def closing_state(session, instrument_key: str, trading_date: date, lot_size: int | None) -> dict:
    current = session.get(DailyClosingOI, (instrument_key, trading_date))
    previous = previous_daily_close(session, instrument_key, trading_date)
    delta = current.oi - previous.oi if current is not None and previous is not None else None
    return dict(
        status="available" if current is not None else "pending",
        instrument_key=instrument_key, trading_date=trading_date,
        source=current.source if current else None,
        closing_oi=current.oi if current else None,
        closing_oi_lots=to_lots(current.oi, lot_size) if current else None,
        closing_price=current.close_price if current else None,
        previous_close_date=previous.trading_date if previous else None,
        previous_close_source=previous.source if previous else None,
        previous_close_oi=previous.oi if previous else None,
        previous_close_oi_lots=to_lots(previous.oi, lot_size) if previous else None,
        daily_change_oi=delta, daily_change_oi_lots=to_lots(delta, lot_size),
        fetched_at=current.fetched_at if current else None,
    )
