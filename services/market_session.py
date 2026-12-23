from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


IST = ZoneInfo("Asia/Kolkata")
MARKET_OPEN = time(9, 15)
CASH_MARKET_CLOSE = time(15, 30)
MARKET_CLOSE = time(15, 40)  # NSE equity derivatives session


def now_ist() -> datetime:
    return datetime.now(IST)


def is_collection_session(moment: datetime | None = None) -> bool:
    from services.market_calendar import trading_day_info

    current = moment.astimezone(IST) if moment else now_ist()
    minute = current.time().replace(second=0, microsecond=0, tzinfo=None)
    info = trading_day_info(current.date())
    if not info["is_trading_day"]:
        return False
    if info["start"] is not None:
        return info["start"] <= current <= info["end"] + timedelta(seconds=59)
    return MARKET_OPEN <= minute <= MARKET_CLOSE


def collection_schedule_slots(interval_minutes: int) -> dict[int, list[int]]:
    """Return clock times for market-session collection, anchored at 09:15 IST."""
    if interval_minutes < 1:
        raise ValueError("interval_minutes must be at least 1")
    current = datetime.combine(date.today(), MARKET_OPEN)
    close = datetime.combine(date.today(), MARKET_CLOSE)
    slots: dict[int, list[int]] = {}
    while current <= close:
        slots.setdefault(current.hour, []).append(current.minute)
        current += timedelta(minutes=interval_minutes)
    return slots

def snapshot_bucket(moment: datetime, interval_minutes: int) -> datetime:
    current = moment.astimezone(IST)
    minute = current.minute - current.minute % interval_minutes
    return current.replace(minute=minute, second=0, microsecond=0)
