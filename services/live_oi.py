"""Live broker OI uses the current and previous OI from the same V3 quote."""
from datetime import datetime

from api.upstox_client import UpstoxError
from services.closing_oi import whole_quantity
from services.market_calendar import previous_trading_day, quote_trading_day
from services.market_session import IST
from services.oi_units import valid_lot_size, with_oi_lots


def quote_oi_change(quote):
    current = whole_quantity(quote.get("oi"))
    previous = whole_quantity(quote.get("previous_oi"))
    return current, previous, current - previous if current is not None and previous is not None else None


def quote_session_date(quote):
    try:
        return datetime.fromtimestamp(float(quote.get("ohlc", {}).get("ts")) / 1000, IST).date()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def live_futures_state(client, underlying, future, moment):
    key = str(future["instrument_key"])
    quotes = client.full_quotes([key, underlying["instrument_key"]])
    quote = quotes.get(key)
    if not quote or quote.get("instrument_token") != key:
        raise UpstoxError("The selected futures contract was missing from the Upstox V3 quote.")
    # Instrument-master trading_symbol and quote symbol use different display
    # formats (e.g. "SAGILITY FUT ..." versus "SAGILITY26NOVFUT"). The exact
    # instrument_token is the shared contract identifier across both APIs.
    day = quote_trading_day(moment)
    session_day = quote_session_date(quote)
    # The response timestamp is retrieval time, not proof that its OI is today's.
    matches = session_day == day
    oi, previous, change = quote_oi_change(quote)
    spot = quotes.get(underlying["instrument_key"], {}).get("last_price")
    price = quote.get("last_price")
    return with_oi_lots(dict(
        symbol=underlying["symbol"], contract_symbol=quote.get("symbol"), instrument_key=key,
        expiry=future["parsed_expiry"], lot_size=valid_lot_size(future.get("lot_size")),
        trading_date=day, quote_session_date=session_day, session_matches=matches,
        timestamp=quote.get("timestamp"), retrieved_at=moment,
        last_trade_time=quote.get("last_trade_time"), data_source="UPSTOX_QUOTE_V3",
        oi_baseline_source="UPSTOX_QUOTE_PREVIOUS_OI", previous_close_date=previous_trading_day(day),
        previous_close_oi=previous if matches else None,
        futures_oi=oi if matches else None, futures_daily_change_oi=change if matches else None,
        spot_price=spot, futures_price=price, futures_volume=quote.get("volume"),
        futures_premium=None if price is None or spot is None else price - spot,
        status="available" if matches and oi is not None and change is not None else "unavailable",
    ))
