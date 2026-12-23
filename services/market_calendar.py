"""Broker trading calendar; public data cached across the API and collector."""
import json
import os
import tempfile
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from time import time
from zoneinfo import ZoneInfo

from api.upstox_client import UpstoxError

IST = ZoneInfo("Asia/Kolkata")
CALENDAR_PATH = Path(__file__).resolve().parent.parent / "output" / "market-calendar.json"


@lru_cache(maxsize=4)
def _read_calendar(path: str, modified: float) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def calendar_data() -> dict:
    try:
        return _read_calendar(str(CALENDAR_PATH), CALENDAR_PATH.stat().st_mtime)
    except OSError:
        return {}


def refresh_market_calendar(client, *, force=False) -> None:
    cached = calendar_data()
    year = datetime.now(IST).year
    if not force and cached.get("year") == year and time() - cached.get("fetched_at", 0) < 21600:
        return
    rows = client._get("/v2/market/holidays", {})
    if not isinstance(rows, list):
        raise UpstoxError("The broker trading calendar response was malformed.")
    valid = []
    for row in rows:
        try:
            date.fromisoformat(row["date"])
            if not isinstance(row.get("closed_exchanges"), list) or not isinstance(row.get("open_exchanges"), list):
                continue
            valid.append(row)
        except (KeyError, TypeError, ValueError):
            continue
    CALENDAR_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not valid:
        raise UpstoxError("The broker trading calendar contained no valid session records.")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CALENDAR_PATH.parent, delete=False) as output:
        json.dump(dict(year=year, fetched_at=time(), days=valid), output)
        temporary = output.name
    os.replace(temporary, CALENDAR_PATH)


def trading_day_info(day: date, exchange="NFO") -> dict:
    for row in calendar_data().get("days", []):
        if row["date"] != day.isoformat():
            continue
        session = next((item for item in row["open_exchanges"] if item.get("exchange") == exchange), None)
        if session:
            return dict(is_trading_day=True, description=row.get("description"),
                        start=datetime.fromtimestamp(session["start_time"] / 1000, IST),
                        end=datetime.fromtimestamp(session["end_time"] / 1000, IST))
        if exchange in row["closed_exchanges"]:
            return dict(is_trading_day=False, description=row.get("description"), start=None, end=None)
    return dict(is_trading_day=day.weekday() < 5, description=None, start=None, end=None)


def previous_trading_day(day: date) -> date:
    for offset in range(1, 32):
        candidate = day - timedelta(days=offset)
        if trading_day_info(candidate)["is_trading_day"]:
            return candidate
    raise ValueError("No previous trading day found in the calendar.")


def quote_trading_day(moment: datetime) -> date:
    local = moment.astimezone(IST)
    info = trading_day_info(local.date())
    if not info["is_trading_day"] or (local.hour, local.minute) < (9, 15):
        return previous_trading_day(local.date())
    return local.date()
