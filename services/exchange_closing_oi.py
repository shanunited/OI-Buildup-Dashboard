"""NSE final futures OI, independent of the broker's daily publication delay."""
from __future__ import annotations

import csv
import io
import logging
import os
import tempfile
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import monotonic, time

import requests

from database.models import DailyClosingOI
from services.closing_oi import latest_publishable_day, store_closing_records, whole_quantity
from services.market_calendar import previous_trading_day, trading_day_info
from services.instruments import INDEX_UNDERLYING_SYMBOLS

SOURCE = "NSE_FO_FINAL"
LOG = logging.getLogger("collector.exchange_closing_oi")
CACHE_DIR = Path(__file__).resolve().parent.parent / "output" / "nse-final"
_attempts = {}
_lock = Lock()


def parse_final_archive(content: bytes, day: date) -> dict:
    output = {}
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if len(names) != 1:
            raise ValueError("NSE final archive must contain exactly one CSV")
        with archive.open(names[0]) as csv_file:
            reader = csv.DictReader(io.TextIOWrapper(csv_file, encoding="utf-8-sig"))
            required = {"TradDt", "Src", "Sgmt", "FinInstrmTp", "FinInstrmId", "TckrSymb", "XpryDt", "OpnIntrst", "ClsPric", "NewBrdLotQty"}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError("NSE final CSV is missing required columns")
            for row in reader:
                if row["FinInstrmTp"] not in ("STF", "IDF"):
                    continue
                try:
                    if date.fromisoformat(row["TradDt"]) != day or row["Src"] != "NSE" or row["Sgmt"] != "FO":
                        continue
                    expiry = date.fromisoformat(row["XpryDt"])
                    quantity = whole_quantity(row["OpnIntrst"])
                    lot = whole_quantity(row["NewBrdLotQty"])
                    close = Decimal(row["ClsPric"])
                    token = row["FinInstrmId"]
                    if quantity is None or not lot or quantity % lot or not token.isdigit() or not close.is_finite():
                        continue
                    output[(f"NSE_FO|{token}", expiry)] = dict(
                        instrument_key=f"NSE_FO|{token}", trading_date=day, oi=quantity,
                        close_price=close, volume=None, source=SOURCE,
                        symbol=row["TckrSymb"], lot_size=lot,
                    )
                except (ValueError, TypeError, InvalidOperation):
                    continue
    if not output:
        raise ValueError("NSE final archive contains no valid futures records for the requested date")
    return output


@lru_cache(maxsize=4)
def _cached_archive(path: str, modified: float) -> dict:
    day = date.fromisoformat(Path(path).stem)
    return parse_final_archive(Path(path).read_bytes(), day)


def final_futures_records(day: date) -> dict:
    if day > latest_publishable_day() or not trading_day_info(day)["is_trading_day"]:
        return {}
    path = CACHE_DIR / f"{day.isoformat()}.zip"
    if path.exists() and time() - path.stat().st_mtime < 21600:
        return _cached_archive(str(path), path.stat().st_mtime)
    with _lock:
        if monotonic() - _attempts.get(day, float("-inf")) < 300:
            return _cached_archive(str(path), path.stat().st_mtime) if path.exists() else {}
        _attempts[day] = monotonic()
    url = f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
    try:
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=(5, 12))
        response.raise_for_status()
        records = parse_final_archive(response.content, day)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=CACHE_DIR, delete=False) as temporary:
            temporary.write(response.content)
            temporary_path = temporary.name
        os.replace(temporary_path, path)
        return records
    except (requests.RequestException, ValueError, OSError, zipfile.BadZipFile) as exc:
        LOG.warning("NSE final OI unavailable for %s: %s", day, exc)
        return _cached_archive(str(path), path.stat().st_mtime) if path.exists() else {}


def refresh_exchange_futures_closes(session, contracts: list[dict], day: date) -> int:
    nse_contracts = [item for item in contracts if item["instrument_key"].startswith("NSE_FO|")]
    if not nse_contracts:
        return 0
    published = final_futures_records(day)
    records = []
    for contract in nse_contracts:
        row = published.get((contract["instrument_key"], contract["expiry"]))
        expected_symbol = INDEX_UNDERLYING_SYMBOLS.get(contract["symbol"], contract["symbol"])
        if not row or row["symbol"] != expected_symbol:
            continue
        if contract.get("lot_size") is not None and contract["lot_size"] != row["lot_size"]:
            LOG.warning("NSE lot-size mismatch for %s", contract["instrument_key"])
            continue
        records.append({key: value for key, value in row.items() if key not in ("symbol", "lot_size")})
    return store_closing_records(session, records)


def ensure_exchange_futures_closes(session, contract: dict, day: date) -> int:
    if not contract["instrument_key"].startswith("NSE_FO|") or day > latest_publishable_day():
        return 0
    updated = 0
    for candidate in (previous_trading_day(day), day):
        current = session.get(DailyClosingOI, (contract["instrument_key"], candidate))
        if current is not None and current.source == SOURCE:
            continue
        updated += refresh_exchange_futures_closes(session, [contract], candidate)
    return updated
