from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, time
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from api.upstox_client import UpstoxClient, UpstoxError
from database.connection import session_scope
from database.models import FuturesSnapshot
from database.repositories import SnapshotRepository
from services.instruments import nearest_index_future, nearest_stock_future, resolve_index, resolve_stock
from services.market_session import snapshot_bucket
from services.option_chain import available_expiries


@dataclass(frozen=True)
class CollectionResult:
    symbol: str
    timestamp: datetime
    expiry: str
    futures_rows: int
    option_rows: int


def _number(value: Any) -> Decimal | None:
    try:
        return None if value is None else Decimal(str(value))
    except (ValueError, TypeError):
        return None


def _integer(value: Any) -> int | None:
    try:
        return None if value is None else int(value)
    except (ValueError, TypeError):
        return None


def _daily_change_oi(current_oi: int | None, previous_close_oi: int | float | None) -> int | None:
    try:
        return None if current_oi is None or previous_close_oi is None else current_oi - int(previous_close_oi)
    except (TypeError, ValueError):
        return None


def _previous_futures_close_oi(session, instrument_key: str, timestamp: datetime) -> int | None:
    previous = session.scalar(
        select(FuturesSnapshot)
        .where(
            FuturesSnapshot.instrument_key == instrument_key,
            FuturesSnapshot.timestamp < timestamp.replace(hour=0, minute=0, second=0, microsecond=0),
            FuturesSnapshot.futures_oi.is_not(None),
        )
        .order_by(FuturesSnapshot.timestamp.desc())
        .limit(1)
    )
    if previous is None:
        return None
    local_time = previous.timestamp.astimezone(timestamp.tzinfo).time()
    if local_time < time(15, 25):
        return None
    return previous.futures_oi


def _previous_weekday(trading_date: date) -> date:
    candidate = trading_date - timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate -= timedelta(days=1)
    return candidate


def _candle_timestamp(candle: list[Any]) -> datetime | None:
    try:
        return datetime.fromisoformat(str(candle[0]))
    except (IndexError, ValueError, TypeError):
        return None


def _historical_close_oi(client: UpstoxClient, instrument_key: str, trading_date: date, interval_minutes: int) -> int | None:
    previous_date = _previous_weekday(trading_date)
    candles = client.historical_candles(
        instrument_key,
        previous_date.isoformat(),
        previous_date.isoformat(),
        "minutes",
        interval_minutes,
    )
    valid = [candle for candle in candles if len(candle) > 6 and _integer(candle[6]) is not None]
    if not valid:
        return None
    valid.sort(key=lambda candle: _candle_timestamp(candle) or datetime.min.replace(tzinfo=timestamp_tz()))
    return _integer(valid[-1][6])


def timestamp_tz():
    from services.market_session import IST

    return IST


class MarketSnapshotCollector:
    def __init__(self, client: UpstoxClient, instruments: list[dict[str, Any]], interval_minutes: int = 5) -> None:
        self.client = client
        self.instruments = instruments
        self.interval_minutes = interval_minutes
        self._previous_close_cache: dict[tuple[str, date], int | None] = {}

    def collect_symbol(self, symbol: str, moment: datetime) -> CollectionResult:
        underlying = resolve_stock(self.instruments, symbol)
        future = nearest_stock_future(self.instruments, symbol)
        try:
            return self._collect_underlying(underlying, future, moment, "EQUITY")
        except Exception as exc:
            raise UpstoxError(
                f"{underlying['symbol']} futures/options collection failed. "
                f"Resolved futures contract={future.get('trading_symbol') or future.get('name')} "
                f"expiry={future.get('parsed_expiry')} instrument_key={future.get('instrument_key')}. "
                f"Reason: {exc}"
            ) from exc

    def collect_index(self, display_name: str, moment: datetime) -> CollectionResult:
        underlying = resolve_index(display_name)
        future = nearest_index_future(self.instruments, display_name)
        try:
            return self._collect_underlying(underlying, future, moment, "INDEX")
        except Exception as exc:
            raise UpstoxError(
                f"{underlying['symbol']} futures/options collection failed. "
                f"Resolved futures contract={future.get('trading_symbol') or future.get('name')} "
                f"expiry={future.get('parsed_expiry')} instrument_key={future.get('instrument_key')}. "
                f"Reason: {exc}"
            ) from exc

    def _collect_underlying(
        self,
        underlying: dict[str, str],
        future: dict[str, Any],
        moment: datetime,
        instrument_type: str,
    ) -> CollectionResult:
        contracts = self.client.option_contracts(underlying["instrument_key"])
        expiries = available_expiries(contracts)
        if not expiries:
            raise UpstoxError(f"No current option expiry is available for {underlying['symbol']}.")
        option_expiry = expiries[0]
        future_key = str(future["instrument_key"])
        quotes = self.client.full_quotes([future_key, underlying["instrument_key"]])
        future_quote = quotes.get(future_key)
        if not future_quote:
            raise UpstoxError(f"No futures quote was returned for {underlying['symbol']}.")
        spot_quote = quotes.get(underlying["instrument_key"])
        spot = spot_quote.get("last_price") if spot_quote else self.client.ltp(underlying["instrument_key"])
        chain = self.client.option_chain(underlying["instrument_key"], option_expiry)
        timestamp = snapshot_bucket(moment, self.interval_minutes)

        option_count = 0
        with session_scope() as session:
            repository = SnapshotRepository(session)
            futures_oi = _integer(future_quote.get("oi"))
            futures_daily_change_oi = _daily_change_oi(futures_oi, self._previous_futures_close_oi(session, future_key, timestamp))
            repository.add_instrument(symbol=underlying["symbol"], name=underlying["name"], instrument_key=underlying["instrument_key"], exchange=underlying["exchange"], instrument_type=instrument_type)
            repository.add_instrument(symbol=underlying["symbol"], name=str(future.get("name") or underlying["name"]), instrument_key=future_key, exchange=str(future.get("exchange") or underlying["exchange"]), instrument_type="FUT")
            repository.add_futures_snapshot(timestamp=timestamp, symbol=underlying["symbol"], instrument_key=future_key, expiry=future["parsed_expiry"], spot_price=Decimal(str(spot)), spot_volume=_integer(spot_quote.get("volume") if spot_quote else None), futures_ltp=_number(future_quote.get("last_price")), futures_oi=futures_oi, futures_daily_change_oi=futures_daily_change_oi, futures_volume=_integer(future_quote.get("volume")), data_source="LIVE")

            for strike in chain:
                for side_name, option_type in (("call_options", "CE"), ("put_options", "PE")):
                    option = strike.get(side_name)
                    market = option.get("market_data") if isinstance(option, dict) else None
                    key = option.get("instrument_key") if isinstance(option, dict) else None
                    if not key or not isinstance(market, dict):
                        continue
                    option_oi = _integer(market.get("oi"))
                    option_daily_change_oi = _daily_change_oi(option_oi, market.get("prev_oi"))
                    repository.add_instrument(symbol=underlying["symbol"], name=f"{underlying['symbol']} {strike.get('strike_price')} {option_type}", instrument_key=str(key), exchange=underlying["exchange"], instrument_type=option_type)
                    repository.add_option_snapshot(timestamp=timestamp, symbol=underlying["symbol"], underlying_instrument_key=underlying["instrument_key"], expiry=datetime.strptime(option_expiry, "%Y-%m-%d").date(), strike_price=Decimal(str(strike["strike_price"])), option_type=option_type, option_instrument_key=str(key), ltp=_number(market.get("ltp")), oi=option_oi, daily_change_oi=option_daily_change_oi, volume=_integer(market.get("volume")), data_source="LIVE")
                    option_count += 1

        return CollectionResult(underlying["symbol"], timestamp, option_expiry, 1, option_count)

    def _previous_futures_close_oi(self, session, instrument_key: str, timestamp: datetime) -> int | None:
        trading_date = timestamp.astimezone(timestamp_tz()).date()
        cache_key = (instrument_key, trading_date)
        if cache_key in self._previous_close_cache:
            return self._previous_close_cache[cache_key]
        baseline = _previous_futures_close_oi(session, instrument_key, timestamp)
        if baseline is None:
            try:
                baseline = _historical_close_oi(self.client, instrument_key, trading_date, self.interval_minutes)
            except UpstoxError:
                baseline = None
        self._previous_close_cache[cache_key] = baseline
        return baseline
