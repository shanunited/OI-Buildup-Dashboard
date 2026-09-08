from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo


IST = ZoneInfo("Asia/Kolkata")
MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)


def now_ist() -> datetime:
    return datetime.now(IST)


def is_collection_session(moment: datetime | None = None) -> bool:
    current = moment.astimezone(IST) if moment else now_ist()
    return current.weekday() < 5 and MARKET_OPEN <= current.time().replace(tzinfo=None) <= MARKET_CLOSE


def snapshot_bucket(moment: datetime, interval_minutes: int) -> datetime:
    current = moment.astimezone(IST)
    minute = current.minute - current.minute % interval_minutes
    return current.replace(minute=minute, second=0, microsecond=0)
