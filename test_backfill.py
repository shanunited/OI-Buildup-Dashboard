"""Backfill regression test for missing 5-minute snapshot buckets."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import delete, func, select

from database.connection import create_schema, session_scope
from database.models import DailyClosingOI, FuturesSnapshot, Instrument, OptionSnapshot
from database.repositories import SnapshotRepository
from services.backfill_service import BackfillService, expected_snapshot_times, get_missing_snapshot_times
from services.market_session import IST, collection_schedule_slots, is_collection_session


class StubUpstoxClient:
    def __init__(self, suffix: str) -> None:
        self.underlying_key = f"NSE_EQ|TEST_BACKFILL_{suffix}"
        self.future_key = f"NSE_FO|TEST_BACKFILL_FUT_{suffix}"
        self.call_key = f"NSE_FO|TEST_BACKFILL_CE_{suffix}"
        self.put_key = f"NSE_FO|TEST_BACKFILL_PE_{suffix}"

    def option_contracts(self, underlying_key: str) -> list[dict]:
        return [
            {"expiry": "2099-09-24", "instrument_key": self.call_key, "instrument_type": "CE", "strike_price": 5300, "lot_size": 100},
            {"expiry": "2099-09-24", "instrument_key": self.put_key, "instrument_type": "PE", "strike_price": 5300, "lot_size": 100},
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
        for minute, index in ((25, 6), (30, 7), (35, 8)):
            if instrument_key == self.underlying_key and minute > 25:
                continue
            timestamp = base.replace(hour=15, minute=minute)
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
        assert unit == "days" and interval == 1
        timestamp = datetime(2026, 8, 27, 0, 0, tzinfo=IST)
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
    full_day = expected_snapshot_times(date(2026, 8, 28), datetime(2026, 8, 28, 16, 0, tzinfo=IST), 5)
    assert len(full_day) == 77 and full_day[-1].time().isoformat() == "15:35:00"
    assert collection_schedule_slots(5)[15][-1] == 40
    assert is_collection_session(datetime(2026, 8, 28, 15, 40, 0, 1, tzinfo=IST))
    assert not is_collection_session(datetime(2026, 8, 28, 15, 41, tzinfo=IST))
    suffix = uuid4().hex[:10]
    client = StubUpstoxClient(suffix)
    symbol = f"BACKFILL_{suffix.upper()}"
    expiry = date(2099, 9, 24)
    instruments = [
        {"segment": "NSE_FO", "instrument_type": "CE", "underlying_type": "EQUITY", "underlying_symbol": symbol, "underlying_key": client.underlying_key, "name": symbol, "exchange": "NSE"},
        {"segment": "NSE_FO", "instrument_type": "FUT", "underlying_type": "EQUITY", "underlying_symbol": symbol, "instrument_key": client.future_key, "name": symbol, "exchange": "NSE", "expiry": expiry.isoformat(), "trading_symbol": f"{symbol} FUT", "lot_size": 100},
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
            if minutes == 0:
                repository.add_option_snapshot(
                    timestamp=timestamp,
                    symbol=symbol,
                    underlying_instrument_key=client.underlying_key,
                    expiry=expiry,
                    strike_price=Decimal("5300"),
                    option_type="CE",
                    option_instrument_key=client.call_key,
                    ltp=Decimal("100"),
                    oi=123,
                    daily_change_oi=23,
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
        assert result.missing_times == 6
        assert result.futures_rows == 4
        assert result.option_rows == 11
        assert futures_count == 6
        assert len(set(timestamps)) == 6
        assert call_daily == 400
        assert session.scalar(select(OptionSnapshot.lot_size).where(OptionSnapshot.option_instrument_key == client.call_key, OptionSnapshot.data_source == "BACKFILL").limit(1)) == 100
        assert session.scalar(select(FuturesSnapshot.lot_size).where(FuturesSnapshot.instrument_key == client.future_key, FuturesSnapshot.data_source == "BACKFILL").limit(1)) == 100
        assert futures_daily == 2000
        assert backfill_sources == 4
        live_call = session.scalar(select(OptionSnapshot).where(OptionSnapshot.option_instrument_key == client.call_key, OptionSnapshot.timestamp == start))
        assert live_call.oi == 123 and live_call.data_source == "LIVE"
        session.execute(delete(OptionSnapshot).where(OptionSnapshot.symbol == symbol, OptionSnapshot.timestamp == start + timedelta(minutes=20)))

    second_result = BackfillService(client, instruments, 5).backfill_symbol(symbol, until)
    assert second_result.missing_times == 1
    assert second_result.futures_rows == 0
    assert second_result.option_rows == 2
    third_result = BackfillService(client, instruments, 5).backfill_symbol(symbol, until)
    assert third_result == type(third_result)(symbol, 0, 0, 0)

    close_result = BackfillService(client, instruments, 5).backfill_symbol(
        symbol, datetime(2026, 8, 28, 15, 40, tzinfo=IST)
    )
    assert close_result.futures_rows == 3 and close_result.option_rows == 6

    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(FuturesSnapshot).where(FuturesSnapshot.symbol == symbol)) == 9
        assert session.scalar(select(func.count()).select_from(OptionSnapshot).where(OptionSnapshot.symbol == symbol)) == 18
        for minute in (30, 35):
            late = session.scalar(select(FuturesSnapshot).where(
                FuturesSnapshot.symbol == symbol,
                FuturesSnapshot.timestamp == start.replace(hour=15, minute=minute),
            ))
            assert late.spot_price == Decimal("5296")
            assert late.spot_volume is None
        session.execute(delete(OptionSnapshot).where(OptionSnapshot.symbol == symbol))
        session.execute(delete(FuturesSnapshot).where(FuturesSnapshot.symbol == symbol))
        session.execute(delete(DailyClosingOI).where(DailyClosingOI.instrument_key.in_([client.future_key, client.call_key, client.put_key])))
        session.execute(delete(Instrument).where(Instrument.instrument_key.in_([client.underlying_key, client.future_key, client.call_key, client.put_key])))

    print("Backfill test: PASS")
    print("Filled missing futures and option buckets through 15:35, preserved live rows, and carried the last cash spot price after 15:30.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
