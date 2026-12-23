from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from api.upstox_client import UpstoxClient, UpstoxError
from database.connection import session_scope
from database.repositories import SnapshotRepository
from services.instruments import nearest_index_future, nearest_stock_future, resolve_index, resolve_stock
from services.market_session import snapshot_bucket
from services.option_chain import available_expiries
from services.oi_units import valid_lot_size
from services.closing_oi import fetch_daily_closes, previous_daily_close, refresh_daily_closes
from services.live_oi import quote_oi_change, quote_session_date


LOG = logging.getLogger("collector.snapshots")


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
    """Only a broker daily record is eligible as the prior closing baseline."""
    previous = previous_daily_close(session, instrument_key, timestamp.astimezone(timestamp_tz()).date())
    return previous.oi if previous else None


def _historical_close_oi(client: UpstoxClient, instrument_key: str, trading_date: date, interval_minutes: int) -> int | None:
    records = fetch_daily_closes(client, instrument_key, trading_date - timedelta(days=20), trading_date - timedelta(days=1))
    return records[-1]["oi"] if records else None


def timestamp_tz():
    from services.market_session import IST

    return IST


class MarketSnapshotCollector:
    def __init__(self, client: UpstoxClient, instruments: list[dict[str, Any]], interval_minutes: int = 5) -> None:
        self.client = client
        self.instruments = instruments
        self.interval_minutes = interval_minutes
        self._previous_close_cache: dict[tuple[str, date], int | None] = {}

    def prefetch_quotes(self, symbols: list[str], indexes: list[str]) -> dict[str, dict[str, Any]]:
        """Fetch spot and nearest-future quotes in as few requests as possible."""
        instrument_keys: set[str] = set()
        for symbol in symbols:
            try:
                underlying = resolve_stock(self.instruments, symbol)
                future = nearest_stock_future(self.instruments, symbol)
            except UpstoxError:
                # The per-target collection path will report the resolution error.
                continue
            instrument_keys.update((underlying["instrument_key"], str(future["instrument_key"])))
        for index in indexes:
            try:
                underlying = resolve_index(index)
                future = nearest_index_future(self.instruments, index)
            except UpstoxError:
                continue
            instrument_keys.update((underlying["instrument_key"], str(future["instrument_key"])))

        ordered_keys = sorted(instrument_keys)
        quotes: dict[str, dict[str, Any]] = {}
        # Upstox accepts at most 500 instrument keys in a full-quotes request.
        request_count = (len(ordered_keys) + 499) // 500
        for start in range(0, len(ordered_keys), 500):
            quotes.update(self.client.full_quotes(ordered_keys[start : start + 500]))
        LOG.info("Prefetched spot/futures quotes: instruments=%d requests=%d", len(ordered_keys), request_count)
        return quotes

    def collect_symbol(
        self,
        symbol: str,
        moment: datetime,
        prefetched_quotes: dict[str, dict[str, Any]] | None = None,
        additional_expiry_indices: tuple[int, ...] = (),
    ) -> CollectionResult:
        underlying = resolve_stock(self.instruments, symbol)
        future = nearest_stock_future(self.instruments, symbol)
        try:
            return self._collect_underlying(
                underlying, future, moment, "EQUITY", prefetched_quotes, additional_expiry_indices
            )
        except Exception as exc:
            raise UpstoxError(
                f"{underlying['symbol']} futures/options collection failed. "
                f"Resolved futures contract={future.get('trading_symbol') or future.get('name')} "
                f"expiry={future.get('parsed_expiry')} instrument_key={future.get('instrument_key')}. "
                f"Reason: {exc}"
            ) from exc

    def collect_index(
        self,
        display_name: str,
        moment: datetime,
        prefetched_quotes: dict[str, dict[str, Any]] | None = None,
        additional_expiry_indices: tuple[int, ...] = (),
    ) -> CollectionResult:
        underlying = resolve_index(display_name)
        future = nearest_index_future(self.instruments, display_name)
        try:
            return self._collect_underlying(
                underlying, future, moment, "INDEX", prefetched_quotes, additional_expiry_indices
            )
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
        prefetched_quotes: dict[str, dict[str, Any]] | None = None,
        additional_expiry_indices: tuple[int, ...] = (),
    ) -> CollectionResult:
        contracts = self.client.option_contracts(underlying["instrument_key"])
        expiries = available_expiries(contracts)
        if not expiries:
            raise UpstoxError(f"No current option expiry is available for {underlying['symbol']}.")
        option_expiry = expiries[0]
        expiry_indexes = (0, *additional_expiry_indices)
        selected_expiries = [(index, expiries[index]) for index in sorted(set(expiry_indexes)) if index < len(expiries)]
        lot_sizes = {str(item.get("instrument_key")): valid_lot_size(item.get("lot_size")) for item in contracts}
        future_lot_size = valid_lot_size(future.get("lot_size"))
        future_key = str(future["instrument_key"])
        if prefetched_quotes is None:
            quotes = self.client.full_quotes([future_key, underlying["instrument_key"]])
        else:
            quotes = prefetched_quotes
        future_quote = quotes.get(future_key)
        if not future_quote:
            raise UpstoxError(f"No futures quote was returned for {underlying['symbol']}.")
        spot_quote = quotes.get(underlying["instrument_key"])
        spot = spot_quote.get("last_price") if spot_quote else self.client.ltp(underlying["instrument_key"])
        chains = []
        for index, expiry in selected_expiries:
            try:
                chains.append((expiry, self.client.option_chain(underlying["instrument_key"], expiry)))
            except UpstoxError:
                if index == 0:
                    raise
                LOG.exception("Additional option expiry fetch failed for %s expiry=%s", underlying["symbol"], expiry)
        timestamp = snapshot_bucket(moment, self.interval_minutes)

        chain_keys = {str(option["instrument_key"]) for _, chain in chains for strike in chain
                      for side in ("call_options", "put_options")
                      if isinstance(option := strike.get(side), dict) and option.get("instrument_key")}
        if any(not lot_sizes.get(key) for key in chain_keys):
            contracts = self.client.option_contracts(underlying["instrument_key"], force_refresh=True)
            lot_sizes = {str(item.get("instrument_key")): valid_lot_size(item.get("lot_size")) for item in contracts}

        option_count = 0
        with session_scope() as session:
            repository = SnapshotRepository(session)
            futures_oi, _, futures_daily_change_oi = quote_oi_change(future_quote)
            if quote_session_date(future_quote) != timestamp.astimezone(timestamp_tz()).date():
                LOG.warning("Futures OI quote is not from the capture session: key=%s quote_day=%s capture=%s", future_key, quote_session_date(future_quote), timestamp)
                futures_oi = futures_daily_change_oi = None
            repository.add_instrument(symbol=underlying["symbol"], name=underlying["name"], instrument_key=underlying["instrument_key"], exchange=underlying["exchange"], instrument_type=instrument_type)
            repository.add_instrument(symbol=underlying["symbol"], name=str(future.get("name") or underlying["name"]), instrument_key=future_key, exchange=str(future.get("exchange") or underlying["exchange"]), instrument_type="FUT", lot_size=future_lot_size)
            repository.add_futures_snapshot(timestamp=timestamp, symbol=underlying["symbol"], instrument_key=future_key, expiry=future["parsed_expiry"], lot_size=future_lot_size, spot_price=Decimal(str(spot)), spot_volume=_integer(spot_quote.get("volume") if spot_quote else None), futures_ltp=_number(future_quote.get("last_price")), futures_oi=futures_oi, futures_daily_change_oi=futures_daily_change_oi, futures_volume=_integer(future_quote.get("volume")), data_source="LIVE_V3")

            for expiry, chain in chains:
                for strike in chain:
                    for side_name, option_type in (("call_options", "CE"), ("put_options", "PE")):
                        option = strike.get(side_name)
                        market = option.get("market_data") if isinstance(option, dict) else None
                        key = option.get("instrument_key") if isinstance(option, dict) else None
                        if not key or not isinstance(market, dict):
                            continue
                        option_oi = _integer(market.get("oi"))
                        option_daily_change_oi = _daily_change_oi(option_oi, market.get("prev_oi"))
                        repository.add_instrument(symbol=underlying["symbol"], name=f"{underlying['symbol']} {strike.get('strike_price')} {option_type}", instrument_key=str(key), exchange=underlying["exchange"], instrument_type=option_type, lot_size=lot_sizes.get(str(key)))
                        repository.add_option_snapshot(timestamp=timestamp, symbol=underlying["symbol"], underlying_instrument_key=underlying["instrument_key"], expiry=datetime.strptime(expiry, "%Y-%m-%d").date(), strike_price=Decimal(str(strike["strike_price"])), option_type=option_type, option_instrument_key=str(key), lot_size=lot_sizes.get(str(key)), ltp=_number(market.get("ltp")), oi=option_oi, daily_change_oi=option_daily_change_oi, volume=_integer(market.get("volume")), data_source="LIVE_V3_CHAIN")
                        option_count += 1

        return CollectionResult(underlying["symbol"], timestamp, option_expiry, 1, option_count)

    def _previous_futures_close_oi(self, session, instrument_key: str, timestamp: datetime) -> int | None:
        trading_date = timestamp.astimezone(timestamp_tz()).date()
        cache_key = (instrument_key, trading_date)
        if cache_key in self._previous_close_cache:
            # Scheduled refreshes can revise a daily record during the day.
            return _previous_futures_close_oi(session, instrument_key, timestamp)
        try:
            refresh_daily_closes(session, self.client, instrument_key,
                                 trading_date - timedelta(days=20), trading_date - timedelta(days=1))
        except UpstoxError:
            LOG.warning("Broker daily closing OI unavailable for %s on %s", instrument_key, trading_date)
        baseline = _previous_futures_close_oi(session, instrument_key, timestamp)
        if baseline is not None:
            self._previous_close_cache[cache_key] = baseline
        return baseline
