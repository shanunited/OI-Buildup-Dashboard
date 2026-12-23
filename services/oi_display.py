"""Use live broker OI during trading and published broker closes afterwards."""
import logging
from datetime import date

from api.upstox_client import UpstoxError
from services.closing_oi import closing_state, refresh_daily_closes
from services.market_calendar import previous_trading_day
from services.oi_units import with_oi_lots

LOG = logging.getLogger(__name__)
BROKER_SOURCES = {"UPSTOX_DAILY", "UPSTOX_EXPIRED_DAILY", "UPSTOX_OPTION_DAILY"}


def broker_closing_state(session, key, day, lot_size):
    state = closing_state(session, key, day, lot_size)
    if state["status"] != "available" or state["source"] not in BROKER_SOURCES:
        return None
    # An absent immediately preceding session must not become a multi-day delta.
    if state["previous_close_date"] != previous_trading_day(day) or state["previous_close_source"] not in BROKER_SOURCES:
        state["daily_change_oi"] = state["daily_change_oi_lots"] = None
        state["previous_close_oi"] = state["previous_close_oi_lots"] = None
    return state


def futures_display_state(session, client, quote, market_open):
    result = {**quote, "oi_mode": "intraday" if market_open else "last_broker_quote"}
    if market_open:
        return result
    day = date.fromisoformat(str(quote["trading_date"]))
    prior = previous_trading_day(day)
    key, size = quote["instrument_key"], quote["lot_size"]
    closing = broker_closing_state(session, key, day, size)
    if closing is None or closing["previous_close_date"] != prior:
        try:
            expiry = date.fromisoformat(str(quote["expiry"]))
            refresh_daily_closes(session, client, key, prior, day, expiry)
            closing = broker_closing_state(session, key, day, size)
        except UpstoxError as exc:
            LOG.warning("Published broker futures OI unavailable: key=%s day=%s: %s", key, day, exc)
    if closing is None:
        return result
    price = closing["closing_price"]
    result.update(
        oi_mode="published_close", data_source=closing["source"],
        status="available", futures_oi=closing["closing_oi"],
        futures_daily_change_oi=closing["daily_change_oi"],
        previous_close_oi=closing["previous_close_oi"],
        previous_close_date=closing["previous_close_date"],
        oi_baseline_source=closing["previous_close_source"],
        closing_fetched_at=closing["fetched_at"],
        futures_price=price,
        futures_premium=None if price is None or quote["spot_price"] is None else float(price) - float(quote["spot_price"]),
    )
    return with_oi_lots(result)
