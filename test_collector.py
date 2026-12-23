"""Collector-to-PostgreSQL integration test using deterministic API-shaped data."""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select

from database.connection import session_scope
from database.models import FuturesSnapshot, Instrument, OptionSnapshot
from services.snapshot_collector import MarketSnapshotCollector


class StubUpstoxClient:
    def __init__(self, suffix: str) -> None:
        self.future_key = f"NSE_FO|TEST_FUT_{suffix}"
        self.call_key = f"NSE_FO|TEST_CE_{suffix}"
        self.put_key = f"NSE_FO|TEST_PE_{suffix}"

    def option_contracts(self, underlying_key: str, *, force_refresh: bool = False) -> list[dict]:
        return [{"expiry": "2099-09-24", "instrument_key": key, "lot_size": 100} for key in (self.call_key, self.put_key)]

    def ltp(self, instrument_key: str) -> float:
        return 5291.40

    def full_quotes(self, instrument_keys: list[str]) -> dict[str, dict]:
        return {self.future_key: {"instrument_token": self.future_key, "last_price": 5302.25, "oi": 125000, "volume": 187300}}

    def historical_candles(self, instrument_key: str, from_date: str, to_date: str, unit: str = "minutes", interval: int = 5) -> list[list]:
        return []

    def option_chain(self, underlying_key: str, expiry_date: str) -> list[dict]:
        return [{
            "strike_price": 5300,
            "call_options": {"instrument_key": self.call_key, "market_data": {"ltp": 164.0, "oi": 10000, "prev_oi": 9500, "volume": 7180}},
            "put_options": {"instrument_key": self.put_key, "market_data": {"ltp": 171.5, "oi": 12000, "prev_oi": 12500, "volume": 6940}},
        }]


def main() -> int:
    suffix = uuid4().hex[:10]
    client = StubUpstoxClient(suffix)
    underlying_key = f"NSE_EQ|TEST_ALKEM_{suffix}"
    instruments = [
        {"segment": "NSE_FO", "instrument_type": "CE", "underlying_type": "EQUITY", "underlying_symbol": "ALKEM", "underlying_key": underlying_key, "name": "ALKEM LABORATORIES LTD"},
        {"segment": "NSE_FO", "instrument_type": "FUT", "underlying_type": "EQUITY", "underlying_symbol": "ALKEM", "instrument_key": client.future_key, "name": "ALKEM LABORATORIES LTD", "expiry": "2099-09-24"},
    ]
    collector = MarketSnapshotCollector(client, instruments, interval_minutes=5)  # type: ignore[arg-type]
    first = datetime(2026, 8, 28, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    collector.collect_symbol("ALKEM", first)
    collector.collect_symbol("ALKEM", first + timedelta(minutes=5))

    keys = [client.future_key, client.call_key, client.put_key, underlying_key]
    with session_scope() as session:
        future_count = session.scalar(select(func.count()).select_from(FuturesSnapshot).where(FuturesSnapshot.instrument_key == client.future_key))
        option_count = session.scalar(select(func.count()).select_from(OptionSnapshot).where(OptionSnapshot.option_instrument_key.in_([client.call_key, client.put_key])))
        call_daily_change = session.scalar(select(OptionSnapshot.daily_change_oi).where(OptionSnapshot.option_instrument_key == client.call_key).limit(1))
        put_daily_change = session.scalar(select(OptionSnapshot.daily_change_oi).where(OptionSnapshot.option_instrument_key == client.put_key).limit(1))
        futures_daily_change = session.scalar(select(FuturesSnapshot.futures_daily_change_oi).where(FuturesSnapshot.instrument_key == client.future_key).limit(1))
        timestamps = list(session.scalars(select(FuturesSnapshot.timestamp).where(FuturesSnapshot.instrument_key == client.future_key).order_by(FuturesSnapshot.timestamp)))
        assert future_count == 2
        assert option_count == 4
        assert call_daily_change == 500
        assert put_daily_change == -500
        assert futures_daily_change is None
        assert len(set(timestamps)) == 2 and timestamps[1] - timestamps[0] == timedelta(minutes=5)
        session.execute(delete(OptionSnapshot).where(OptionSnapshot.option_instrument_key.in_([client.call_key, client.put_key])))
        session.execute(delete(FuturesSnapshot).where(FuturesSnapshot.instrument_key == client.future_key))
        session.execute(delete(Instrument).where(Instrument.instrument_key.in_(keys)))
    print("Collector PostgreSQL integration test: PASS")
    print("Verified 2 futures timestamps and 4 option rows across two 5-minute buckets.")
    print("Verified option Daily Change OI is stored from current oi minus Upstox prev_oi.")
    print("Verified futures Daily Change OI stays NULL without a previous trading-day close.")
    print("Test rows were removed; production tables remain ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
