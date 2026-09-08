"""PostgreSQL foundation smoke test: create, insert, read, verify, clean up."""

from __future__ import annotations

import sys
from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError

from database.connection import DatabaseConfigurationError, create_schema, session_scope
from database.models import FuturesSnapshot, OptionSnapshot
from database.repositories import SnapshotRepository


def main() -> int:
    suffix = uuid4().hex[:10]
    timestamp = datetime.now(ZoneInfo("Asia/Kolkata")).replace(microsecond=0)
    expiry = date(2026, 9, 24)
    future_key = f"TEST_FUT|ALKEM|{suffix}"
    call_key = f"TEST_OPT|ALKEM|5300CE|{suffix}"
    put_key = f"TEST_OPT|ALKEM|5300PE|{suffix}"
    try:
        create_schema()
        with session_scope() as session:
            repository = SnapshotRepository(session)
            repository.add_futures_snapshot(timestamp=timestamp, symbol="ALKEM", instrument_key=future_key, expiry=expiry, spot_price=Decimal("5291.40"), futures_ltp=Decimal("5302.25"), futures_oi=125000, futures_volume=187300)
            for option_type, key, ltp, oi, volume in [
                ("CE", call_key, "164.00", 10000, 7180),
                ("PE", put_key, "171.50", 12000, 6940),
            ]:
                repository.add_option_snapshot(timestamp=timestamp, symbol="ALKEM", underlying_instrument_key="NSE_EQ|INE540L01014", expiry=expiry, strike_price=Decimal("5300"), option_type=option_type, option_instrument_key=key, ltp=Decimal(ltp), oi=oi, volume=volume)
            future, options = repository.snapshots_at("ALKEM", timestamp)
            assert future.futures_oi == 125000
            assert [(item.option_type, item.oi) for item in options] == [("CE", 10000), ("PE", 12000)]
            assert future.timestamp.tzinfo is not None
            session.execute(delete(OptionSnapshot).where(OptionSnapshot.option_instrument_key.in_([call_key, put_key])))
            session.execute(delete(FuturesSnapshot).where(FuturesSnapshot.instrument_key == future_key))
    except DatabaseConfigurationError as exc:
        print(f"CONFIGURATION ERROR: {exc}", file=sys.stderr)
        return 2
    except SQLAlchemyError as exc:
        print(f"DATABASE ERROR: {exc}", file=sys.stderr)
        return 1
    print("PostgreSQL snapshot test: PASS")
    print("Inserted and read ALKEM future, 5300 CE, and 5300 PE snapshots.")
    print("Test snapshot rows were removed; schema and indexes remain.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
