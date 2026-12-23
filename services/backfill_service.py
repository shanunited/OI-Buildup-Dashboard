from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from api.upstox_client import UpstoxClient, UpstoxError
from database.connection import session_scope
from database.models import FuturesSnapshot, OptionSnapshot
from database.repositories import SnapshotRepository
from services.instruments import nearest_index_future, nearest_stock_future, resolve_index, resolve_stock
from services.market_session import CASH_MARKET_CLOSE, IST, MARKET_CLOSE, MARKET_OPEN, snapshot_bucket
from services.oi_analysis import select_around_atm, to_dataframe
from services.option_chain import available_expiries
from services.oi_units import valid_lot_size
from services.snapshot_collector import _daily_change_oi, _integer, _number
from services.closing_oi import refresh_daily_closes, previous_daily_close


LOG = logging.getLogger("collector.backfill")


@dataclass(frozen=True)
class BackfillResult:
    symbol: str
    missing_times: int
    futures_rows: int
    option_rows: int


def expected_snapshot_times(trading_date: date, until: datetime, interval_minutes: int = 5) -> list[datetime]:
    current = datetime.combine(trading_date, MARKET_OPEN, tzinfo=IST)
    session_end = datetime.combine(trading_date, MARKET_CLOSE, tzinfo=IST)
    end = min(snapshot_bucket(until, interval_minutes), session_end)
    times = []
    while current < session_end and current <= end:
        times.append(current)
        current += timedelta(minutes=interval_minutes)
    return times


def get_missing_snapshot_times(symbol: str, trading_date: date, until: datetime, interval_minutes: int = 5) -> list[datetime]:
    expected = set(expected_snapshot_times(trading_date, until, interval_minutes))
    start = datetime.combine(trading_date, MARKET_OPEN, tzinfo=IST)
    end = datetime.combine(trading_date, MARKET_CLOSE, tzinfo=IST)
    with session_scope() as session:
        existing = set(session.scalars(
            select(FuturesSnapshot.timestamp)
            .where(FuturesSnapshot.symbol == symbol, FuturesSnapshot.timestamp >= start, FuturesSnapshot.timestamp <= end)
        ))
    return sorted(expected - existing)


def _candle_timestamp(candle: list[Any]) -> datetime | None:
    try:
        return datetime.fromisoformat(str(candle[0])).astimezone(IST)
    except (IndexError, ValueError, TypeError):
        return None


def _candle_close(candle: list[Any]) -> Decimal | None:
    try:
        return Decimal(str(candle[4]))
    except (IndexError, ValueError, TypeError):
        return None


def _candle_volume(candle: list[Any]) -> int | None:
    return _integer(candle[5] if len(candle) > 5 else None)


def _candle_oi(candle: list[Any]) -> int | None:
    return _integer(candle[6] if len(candle) > 6 else None)


def _candles_by_time(candles: list[list[Any]]) -> dict[datetime, list[Any]]:
    output: dict[datetime, list[Any]] = {}
    for candle in candles:
        timestamp = _candle_timestamp(candle)
        if timestamp is not None:
            output[timestamp.replace(second=0, microsecond=0)] = candle
    return output


class BackfillService:
    def __init__(self, client: UpstoxClient, instruments: list[dict[str, Any]], interval_minutes: int = 5) -> None:
        self.client = client
        self.instruments = instruments
        self.interval_minutes = interval_minutes

    def backfill_symbol(
        self,
        symbol: str,
        until: datetime,
        option_expiry: str | None = None,
        strike_count: int = 5,
    ) -> BackfillResult:
        underlying = resolve_stock(self.instruments, symbol)
        future = nearest_stock_future(self.instruments, symbol)
        return self._backfill_underlying(underlying, future, until, "EQUITY", option_expiry, strike_count)

    def backfill_index(
        self,
        name: str,
        until: datetime,
        option_expiry: str | None = None,
        strike_count: int = 5,
    ) -> BackfillResult:
        underlying = resolve_index(name)
        future = nearest_index_future(self.instruments, name)
        return self._backfill_underlying(underlying, future, until, "INDEX", option_expiry, strike_count)

    def _backfill_underlying(
        self,
        underlying: dict[str, str],
        future: dict[str, Any],
        until: datetime,
        instrument_type: str,
        requested_expiry: str | None,
        strike_count: int,
    ) -> BackfillResult:
        if strike_count not in (3, 5, 7):
            raise ValueError("strike_count must be 3, 5, or 7.")
        trading_date = until.astimezone(IST).date()
        expected = expected_snapshot_times(trading_date, until, self.interval_minutes)
        missing_futures = get_missing_snapshot_times(underlying["symbol"], trading_date, until, self.interval_minutes)
        future_key = str(future["instrument_key"])
        future_lot_size = valid_lot_size(future.get("lot_size"))
        contracts = self.client.option_contracts(underlying["instrument_key"])
        expiries = available_expiries(contracts)
        if not expiries:
            raise UpstoxError(f"No current option expiry is available for {underlying['symbol']}.")
        option_expiry = requested_expiry or expiries[0]
        if option_expiry not in expiries:
            raise UpstoxError(f"Expiry {option_expiry} is not available for {underlying['symbol']}.")
        option_count = 0
        future_count = 0

        latest_spot = self.client.ltp(underlying["instrument_key"])
        live_frame, atm = select_around_atm(
            to_dataframe(self.client.option_chain(underlying["instrument_key"], option_expiry)),
            latest_spot,
            strike_count // 2,
        )
        selected_strikes = {Decimal(str(value)) for value in live_frame["strike_price"].tolist()}
        option_contracts = self._selected_option_contracts(contracts, option_expiry, selected_strikes)
        option_keys = [str(contract["instrument_key"]) for contract in option_contracts]
        with session_scope() as session:
            existing_options = set(session.execute(
                select(OptionSnapshot.option_instrument_key, OptionSnapshot.timestamp).where(
                    OptionSnapshot.symbol == underlying["symbol"],
                    OptionSnapshot.option_instrument_key.in_(option_keys),
                    OptionSnapshot.timestamp >= expected[0],
                    OptionSnapshot.timestamp <= expected[-1],
                )
            ).all()) if expected and option_keys else set()
        missing_options = {
            key: [timestamp for timestamp in expected if (key, timestamp) not in existing_options]
            for key in option_keys
        }
        missing_slots = set(missing_futures)
        missing_slots.update(timestamp for times in missing_options.values() for timestamp in times)
        if not missing_slots:
            return BackfillResult(underlying["symbol"], 0, 0, 0)

        spot_candles: dict[datetime, list[Any]] = {}
        futures_candles: dict[datetime, list[Any]] = {}
        previous_future_close = None
        if missing_futures:
            try:
                spot_candles = _candles_by_time(self.client.intraday_candles(underlying["instrument_key"], "minutes", self.interval_minutes))
                futures_candles = _candles_by_time(self.client.intraday_candles(future_key, "minutes", self.interval_minutes))
            except UpstoxError as exc:
                raise UpstoxError(f"{underlying['symbol']} backfill candle fetch failed: {exc}") from exc
            previous_future_close = self._previous_close_oi_from_upstox(future_key, trading_date)
        option_candles = self._option_candles_with_baselines(
            [contract for contract in option_contracts if missing_options[str(contract["instrument_key"])]],
            trading_date,
        )

        with session_scope() as session:
            repository = SnapshotRepository(session)
            repository.add_instrument(symbol=underlying["symbol"], name=underlying["name"], instrument_key=underlying["instrument_key"], exchange=underlying["exchange"], instrument_type=instrument_type)
            repository.add_instrument(symbol=underlying["symbol"], name=str(future.get("name") or underlying["name"]), instrument_key=future_key, exchange=str(future.get("exchange") or underlying["exchange"]), instrument_type="FUT", lot_size=future_lot_size)
            for timestamp in missing_futures:
                spot_candle = spot_candles.get(timestamp)
                carried_spot = False
                if spot_candle is None and timestamp.time() >= CASH_MARKET_CLOSE:
                    earlier_spot_times = [spot_time for spot_time in spot_candles if spot_time <= timestamp]
                    if earlier_spot_times:
                        spot_candle = spot_candles[max(earlier_spot_times)]
                        carried_spot = True
                future_candle = futures_candles.get(timestamp)
                spot_close = _candle_close(spot_candle) if spot_candle else None
                if spot_candle is None or future_candle is None or spot_close is None:
                    continue
                futures_oi = _candle_oi(future_candle)
                repository.add_futures_snapshot(
                    timestamp=timestamp,
                    symbol=underlying["symbol"],
                    instrument_key=future_key,
                    expiry=future["parsed_expiry"],
                    lot_size=future_lot_size,
                    spot_price=spot_close,
                    spot_volume=None if carried_spot else _candle_volume(spot_candle),
                    futures_ltp=_candle_close(future_candle),
                    futures_oi=futures_oi,
                    futures_daily_change_oi=_daily_change_oi(futures_oi, previous_future_close),
                    futures_volume=_candle_volume(future_candle),
                    data_source="BACKFILL",
                )
                future_count += 1
            for contract in option_contracts:
                key = str(contract["instrument_key"])
                candle_data = option_candles.get(key, {})
                for timestamp in missing_options[key]:
                    candle = candle_data.get("candles", {}).get(timestamp)
                    if candle is None:
                        continue
                    option_oi = _candle_oi(candle)
                    repository.add_instrument(symbol=underlying["symbol"], name=f"{underlying['symbol']} {contract['strike_price']} {contract['option_type']}", instrument_key=str(contract["instrument_key"]), exchange=underlying["exchange"], instrument_type=contract["option_type"], lot_size=contract["lot_size"])
                    repository.add_option_snapshot(
                        timestamp=timestamp,
                        symbol=underlying["symbol"],
                        underlying_instrument_key=underlying["instrument_key"],
                        expiry=datetime.strptime(option_expiry, "%Y-%m-%d").date(),
                        strike_price=Decimal(str(contract["strike_price"])),
                        option_type=contract["option_type"],
                        option_instrument_key=str(contract["instrument_key"]),
                        lot_size=contract["lot_size"],
                        ltp=_candle_close(candle),
                        oi=option_oi,
                        daily_change_oi=_daily_change_oi(option_oi, candle_data.get("previous_close_oi")),
                        volume=_candle_volume(candle),
                        data_source="BACKFILL",
                    )
                    option_count += 1
        LOG.info("Backfilled %s: missing=%d futures=%d options=%d", underlying["symbol"], len(missing_slots), future_count, option_count)
        return BackfillResult(underlying["symbol"], len(missing_slots), future_count, option_count)

    def _previous_close_oi_from_upstox(self, instrument_key: str, trading_date: date) -> int | None:
        with session_scope() as session:
            refresh_daily_closes(session, self.client, instrument_key,
                                 trading_date - timedelta(days=20), trading_date - timedelta(days=1))
            previous = previous_daily_close(session, instrument_key, trading_date)
            return previous.oi if previous else None

    def _selected_option_contracts(self, contracts: list[dict[str, Any]], expiry: str, selected_strikes: set[Decimal]) -> list[dict[str, Any]]:
        selected = []
        for item in contracts:
            if str(item.get("expiry")) != expiry:
                continue
            raw_strike = item.get("strike_price")
            if raw_strike is None:
                continue
            strike = Decimal(str(raw_strike))
            option_type = str(item.get("instrument_type") or "").upper()
            if strike in selected_strikes and option_type in {"CE", "PE"} and item.get("instrument_key"):
                selected.append({
                    "instrument_key": str(item["instrument_key"]),
                    "strike_price": strike,
                    "option_type": option_type,
                    "lot_size": valid_lot_size(item.get("lot_size")),
                })
        return selected

    def _option_candles_with_baselines(self, option_contracts: list[dict[str, Any]], trading_date: date) -> dict[str, dict[str, Any]]:
        output: dict[str, dict[str, Any]] = {}
        for contract in option_contracts:
            key = str(contract["instrument_key"])
            try:
                output[key] = {
                    "candles": _candles_by_time(self.client.intraday_candles(key, "minutes", self.interval_minutes)),
                    "previous_close_oi": self._previous_close_oi_from_upstox(key, trading_date),
                }
            except UpstoxError:
                LOG.exception("Option backfill candle fetch failed for %s %s %s", contract.get("strike_price"), contract.get("option_type"), key)
        return output
