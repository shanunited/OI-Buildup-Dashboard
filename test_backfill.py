"""Backfill regression test for missing 5-minute snapshot buckets."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import delete, func, select

from database.connection import create_schema, session_scope
from database.models import FuturesSnapshot, Instrument, OptionSnapshot
from database.repositories import SnapshotRepository
from services.backfill_service import BackfillService, get_missing_snapshot_times
from services.market_session import IST


class StubUpstoxClient:
    def __init__(self, suffix: str) -> None:
        self.underlying_key = f"NSE_EQ|TEST_BACKFILL_{suffix}"
        self.future_key = f"NSE_FO|TEST_BACKFILL_FUT_{suffix}"
        self.call_key = f"NSE_FO|TEST_BACKFILL_CE_{suffix}"
        self.put_key = f"NSE_FO|TEST_BACKFILL_PE_{suffix}"

    def option_contracts(self, underlying_key: str) -> list[dict]:
        return [
            {"expiry": "2099-09-24", "instrument_key": self.call_key, "instrument_type": "CE", "strike_price": 5300},
            {"expiry": "2099-09-24", "instrument_key": self.put_key, "instrument_type": "PE", "strike_price": 5300},
        ]

    def ltp(self, instrument_key: str) -> float:
        return 5291.40

    def option_chain(self, underlying_key: str, expiry_date: str) -> list[dict]:
        return [{
            "strike_price": 5300,
            "call_options": {"instrument_key": self.call_key, "market_data": {"ltp": 164.0, "oi": 5400, "prev_oi": 5000, "volume": 7000}},
            "put_options": {"instrument_key": self.put_key, "market_data": {"ltp": 171.5, "oi": 6600, "prev_oi": 6000, "volume": 9000}},
        }]

    def intraday_candles(self, instrument_key: str, unit: str = "minutes", interval: int = 5) -> list[list]:
        base = datetime(2026, 8, 28, 9, 15, tzinfo=IST)
        candles = []
        for index in range(6):
            timestamp = base + timedelta(minutes=index * 5)
            if instrument_key == self.future_key:
                close, volume, oi = 5300 + index, 1000 + index, 100000 + index * 500
            elif instrument_key == self.call_key:
                close, volume, oi = 100 + index, 2000 + index, 5000 + index * 100
            elif instrument_key == self.put_key:
                close, volume, oi = 120 + index, 3000 + index, 6000 + index * 100
            else:
                close, volume, oi = 5290 + index, 4000 + index, 0
            candles.append([timestamp.isoformat(), close, close, close, close, volume, oi])
        return candles

    def historical_candles(self, instrument_key: str, from_date: str, to_date: str, unit: str = "minutes", interval: int = 5) -> list[list]:
        timestamp = datetime(2026, 8, 27, 15, 25, tzinfo=IST)
        if instrument_key == self.future_key:
            oi = 100000
        elif instrument_key == self.call_key:
            oi = 5000
        elif instrument_key == self.put_key:
            oi = 6000
        else:
            oi = 0
        return [[timestamp.isoformat(), 1, 1, 1, 1, 1, oi]]


def main() -> int:
    create_schema()
    suffix = uuid4().hex[:10]
    client = StubUpstoxClient(suffix)
    symbol = f"BACKFILL_{suffix.upper()}"
    expiry = date(2099, 9, 24)
    instruments = [
        {"segment": "NSE_FO", "instrument_type": "CE", "underlying_type": "EQUITY", "underlying_symbol": symbol, "underlying_key": client.underlying_key, "name": symbol, "exchange": "NSE"},
        {"segment": "NSE_FO", "instrument_type": "FUT", "underlying_type": "EQUITY", "underlying_symbol": symbol, "instrument_key": client.future_key, "name": symbol, "exchange": "NSE", "expiry": expiry.isoformat(), "trading_symbol": f"{symbol} FUT"},
    ]
    start = datetime(2026, 8, 28, 9, 15, tzinfo=IST)
    with session_scope() as session:
        repository = SnapshotRepository(session)
        for minutes in (0, 15):
            timestamp = start + timedelta(minutes=minutes)
            repository.add_futures_snapshot(
                timestamp=timestamp,
                symbol=symbol,
                instrument_key=client.future_key,
                expiry=expiry,
                spot_price=Decimal("5290"),
                futures_ltp=Decimal("5300"),
                futures_oi=100000,
                futures_daily_change_oi=0,
                futures_volume=1000,
                data_source="LIVE",
            )

    until = datetime(2026, 8, 28, 9, 40, tzinfo=IST)
    missing_before = get_missing_snapshot_times(symbol, start.date(), until, 5)
    result = BackfillService(client, instruments, 5).backfill_symbol(symbol, until)

    with session_scope() as session:
        timestamps = list(session.scalars(select(FuturesSnapshot.timestamp).where(FuturesSnapshot.symbol == symbol).order_by(FuturesSnapshot.timestamp)))
        futures_count = session.scalar(select(func.count()).select_from(FuturesSnapshot).where(FuturesSnapshot.symbol == symbol))
        call_daily = session.scalar(select(OptionSnapshot.daily_change_oi).where(OptionSnapshot.option_instrument_key == client.call_key, OptionSnapshot.timestamp == start + timedelta(minutes=20)))
        futures_daily = session.scalar(select(FuturesSnapshot.futures_daily_change_oi).where(FuturesSnapshot.instrument_key == client.future_key, FuturesSnapshot.timestamp == start + timedelta(minutes=20)))
        backfill_sources = session.scalar(select(func.count()).select_from(FuturesSnapshot).where(FuturesSnapshot.symbol == symbol, FuturesSnapshot.data_source == "BACKFILL"))
        assert len(missing_before) == 4
        assert result.futures_rows == 4
        assert futures_count == 6
        assert len(set(timestamps)) == 6
        assert call_daily == 400
        assert futures_daily == 2000
        assert backfill_sources == 4
        session.execute(delete(OptionSnapshot).where(OptionSnapshot.symbol == symbol))
        session.execute(delete(FuturesSnapshot).where(FuturesSnapshot.symbol == symbol))
        session.execute(delete(Instrument).where(Instrument.instrument_key.in_([client.underlying_key, client.future_key, client.call_key, client.put_key])))

    print("Backfill test: PASS")
    print("Filled only missing 5-minute buckets, preserved existing rows, and reconstructed Daily Change OI from previous-session close.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
