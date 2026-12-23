"""Read-only HTTP API for the data already used by the Streamlit dashboard."""

from __future__ import annotations

import hashlib
import hmac
import math
import os
import time
from datetime import date, datetime, time as clock_time, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.upstox_client import UpstoxClient, UpstoxError
from database.connection import session_scope
from database.models import FuturesSnapshot
from services.historical_oi import (
    get_futures_daily_change_series,
    get_futures_history,
    get_futures_rolling_series,
    get_option_rolling_series,
    get_options_daily_change_series,
)
from services.backfill_service import BackfillService
from services.instruments import INDEX_INSTRUMENTS, download_derivative_instruments, download_nse_instruments, fno_stocks, resolve_index, resolve_stock, nearest_index_future, nearest_stock_future
from services.market_session import IST, MARKET_OPEN, is_collection_session, now_ist
from services.oi_analysis import select_around_atm, summary, to_dataframe
from services.oi_units import to_lots, valid_lot_size, with_oi_lots
from services.option_chain import available_expiries
from services.snapshot_collector import MarketSnapshotCollector
from services.closing_oi import closing_state
from services.live_oi import live_futures_state
from services.oi_display import futures_display_state, broker_closing_state
from services.market_calendar import refresh_market_calendar, trading_day_info, previous_trading_day, quote_trading_day
from services.option_closing_oi import ensure_option_closes, option_metadata, option_closing_states
from services.tracked_targets import add_tracked_target


load_dotenv()
app = FastAPI(title="OI Analytics API", version="0.1.0")
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "design-templates"
app.mount("/assets", StaticFiles(directory=WEB_DIR), name="assets")
if TEMPLATES_DIR.exists():
    app.mount("/templates", StaticFiles(directory=TEMPLATES_DIR, html=True), name="templates")
basic_auth = HTTPBasic(auto_error=False)
InstrumentKind = Literal["index", "stock"]


class CaptureRequest(BaseModel):
    kind: InstrumentKind
    symbol: str


class BackfillRequest(CaptureRequest):
    expiry: date
    strikes: int = 7


def require_dashboard_login(
    credentials: Annotated[HTTPBasicCredentials | None, Depends(basic_auth)],
) -> None:
    """Use the credentials already configured for the Streamlit dashboard."""
    username = os.getenv("DASHBOARD_USERNAME", "").strip()
    salt = os.getenv("DASHBOARD_PASSWORD_SALT", "").strip()
    expected_hash = os.getenv("DASHBOARD_PASSWORD_HASH", "").strip()
    authenticated = False
    if credentials and username and salt and expected_hash:
        try:
            derived_hash = hashlib.pbkdf2_hmac(
                "sha256", credentials.password.encode("utf-8"), bytes.fromhex(salt), 600_000
            ).hex()
            authenticated = hmac.compare_digest(credentials.username, username) and hmac.compare_digest(
                derived_hash, expected_hash
            )
        except ValueError:
            pass
    if not authenticated:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid dashboard credentials.",
            headers={"WWW-Authenticate": "Basic"},
        )


def get_upstox_client() -> UpstoxClient:
    token = os.getenv("UPSTOX_ACCESS_TOKEN", "").strip()
    if not token:
        raise HTTPException(status_code=503, detail="UPSTOX_ACCESS_TOKEN is missing.")
    return UpstoxClient(token)


def get_db():
    with session_scope() as session:
        yield session


@lru_cache(maxsize=2)
def _nse_instruments(six_hour_bucket: int) -> list[dict]:
    return download_nse_instruments()


@lru_cache(maxsize=2)
def _derivative_instruments(six_hour_bucket: int) -> list[dict]:
    return download_derivative_instruments()


def _stocks() -> list[dict[str, str]]:
    return fno_stocks(_nse_instruments(int(time.time() // (6 * 60 * 60))))


def _instrument(kind: InstrumentKind, symbol: str) -> dict[str, str]:
    try:
        return resolve_index(symbol) if kind == "index" else resolve_stock(
            _nse_instruments(int(time.time() // (6 * 60 * 60))), symbol
        )
    except UpstoxError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.exception_handler(UpstoxError)
def upstox_error_handler(_request, exc: UpstoxError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/instruments", dependencies=[Depends(require_dashboard_login)])
def instruments(kind: InstrumentKind) -> dict:
    items = [resolve_index(name) for name in INDEX_INSTRUMENTS] if kind == "index" else _stocks()
    return {"kind": kind, "items": items}


@app.get("/api/expiries", dependencies=[Depends(require_dashboard_login)])
def expiries(
    kind: InstrumentKind,
    symbol: str,
    client: Annotated[UpstoxClient, Depends(get_upstox_client)],
) -> dict:
    instrument = _instrument(kind, symbol)
    contracts = client.option_contracts(instrument["instrument_key"])
    return {"symbol": instrument["symbol"], "expiries": available_expiries(contracts)}


@app.get("/api/market/overview", dependencies=[Depends(require_dashboard_login)])
def market_overview(
    kind: InstrumentKind,
    symbol: str,
    expiry: date,
    client: Annotated[UpstoxClient, Depends(get_upstox_client)],
    session: Annotated[Session, Depends(get_db)],
    strikes: int = 7,
) -> dict:
    if strikes not in (3, 5, 7):
        raise HTTPException(status_code=422, detail="strikes must be 3, 5, or 7.")
    refresh_market_calendar(client)
    moment = now_ist()
    market_open = is_collection_session(moment)
    quote_day = quote_trading_day(moment)
    instrument = _instrument(kind, symbol)
    master = _derivative_instruments(int(time.time() // (6 * 60 * 60)))
    future = nearest_index_future(master, symbol) if kind == "index" else nearest_stock_future(master, symbol)
    futures_quote = live_futures_state(client, instrument, future, moment)
    contracts = client.option_contracts(instrument["instrument_key"])
    expiry_text = expiry.isoformat()
    if expiry_text not in available_expiries(contracts):
        raise HTTPException(status_code=422, detail="Expiry is not available for this instrument.")
    futures_display = futures_display_state(session, client, futures_quote, market_open)
    spot = futures_quote["spot_price"]
    if spot is None:
        spot = client.ltp(instrument["instrument_key"])
    chain = client.option_chain(instrument["instrument_key"], expiry_text)
    frame, atm = select_around_atm(
        to_dataframe(chain),
        spot,
        strikes // 2,
    )
    selected_strikes = frame["strike_price"].sort_values().drop_duplicates()
    interval = float(selected_strikes.diff().dropna().median()) if len(selected_strikes) > 1 else None
    matching = [item for item in contracts if str(item.get("expiry")) == expiry_text]
    rows = frame.astype(object).where(frame.notna(), None).to_dict(orient="records")
    contract_sizes = {str(item.get("instrument_key")): valid_lot_size(item.get("lot_size")) for item in contracts}
    chain_by_strike = {float(item["strike_price"]): item for item in chain if item.get("strike_price") is not None}
    closing_contracts = [dict(instrument_key=str(item["instrument_key"]), strike_price=item["strike_price"],
                              option_type=item["instrument_type"], lot_size=valid_lot_size(item.get("lot_size")))
                         for item in matching if item.get("instrument_type") in ("CE", "PE")
                         and item.get("strike_price") in set(selected_strikes)]
    if not market_open:
        ensure_option_closes(session, client, instrument["instrument_key"], expiry, quote_day, closing_contracts)
    issues = 0
    published_options = 0
    for row in rows:
        for side, key in (("call", "call_options"), ("put", "put_options")):
            option = chain_by_strike.get(row["strike_price"], {}).get(key) or {}
            size = contract_sizes.get(str(option.get("instrument_key")))
            row[side + "_lot_size"] = size
            row[side + "_oi_mode"] = "intraday" if market_open else "last_broker_quote"
            row[side + "_quote_oi"] = row[side + "_oi"]
            row[side + "_quote_daily_change_oi"] = row[side + "_daily_change_oi"]
            closing = broker_closing_state(session, str(option.get("instrument_key")), quote_day, size) if not market_open else None
            if closing:
                published_options += 1
                row[side + "_oi_mode"] = "published_close"
                row[side + "_oi"] = closing["closing_oi"]
                row[side + "_daily_change_oi"] = closing["daily_change_oi"]
            for metric in (side + "_oi", side + "_daily_change_oi"):
                row[metric + "_lots"] = to_lots(row[metric], size)
                issues += row[metric] is not None and row[metric + "_lots"] is None
    lot_frame = frame.copy()
    # The raw-unit and lot summaries must use the same selected source as the rows.
    for metric in ("call_oi", "put_oi", "call_daily_change_oi", "put_daily_change_oi"):
        frame[metric] = [row[metric] for row in rows]
    for metric in ("call_oi", "put_oi", "call_daily_change_oi", "put_daily_change_oi"):
        lot_frame[metric] = [row[metric + "_lots"] for row in rows]
    lot_analytics = summary(lot_frame)
    for metric, maximum in (("call_oi", "max_call_oi_strike"), ("put_oi", "max_put_oi_strike"), ("call_daily_change_oi", "max_call_change_strike"), ("put_daily_change_oi", "max_put_change_strike")):
        if lot_frame[metric].isna().any():
            lot_analytics[metric] = lot_analytics[maximum] = None
    if lot_analytics["call_oi"] is None or lot_analytics["put_oi"] is None:
        lot_analytics["pcr_oi"] = None
    if lot_analytics["call_daily_change_oi"] is None or lot_analytics["put_daily_change_oi"] is None:
        lot_analytics["pcr_change_oi"] = None
    return {
        "oi_display_unit": "lots",
        "oi_conversion_issue_count": issues,
        "instrument": instrument,
        "expiry": expiry_text,
        "expiry_kind": "Weekly" if any(item.get("weekly") for item in matching) else "Monthly",
        "spot": spot,
        "atm": atm,
        "strike_interval": interval,
        "as_of": moment.isoformat(),
        "futures_quote": jsonable_encoder(futures_quote),
        "futures_display": jsonable_encoder(futures_display),
        "market_open": market_open,
        "oi_mode": "intraday" if market_open else "published_close" if published_options == len(rows) * 2 else "mixed_after_close" if published_options else "last_broker_quote",
        "oi_trading_date": quote_day.isoformat(),
        "market_note": (f"Market closed: OI for {quote_day} uses published Upstox daily records where available. Any remaining quote values are labelled provisional." if not market_open else "Market open. OI change uses the current broker quote and its previous-session OI."),
        "rows": rows,
        # These are the same headline totals and concentration levels that were
        # calculated in the Streamlit components, now available to any UI.
        "analytics": jsonable_encoder(summary(frame)),
        "analytics_lots": jsonable_encoder(lot_analytics),
    }


@app.get("/api/history", dependencies=[Depends(require_dashboard_login)])
def history(
    symbol: str,
    expiry: date,
    session: Annotated[Session, Depends(get_db)],
    client: Annotated[UpstoxClient, Depends(get_upstox_client)],
    trading_date: date | None = None,
    sampling_minutes: int = 5,
    strikes: Annotated[list[float] | None, Query()] = None,
) -> dict:
    refresh_market_calendar(client)
    if sampling_minutes not in (5, 15, 30):
        raise HTTPException(status_code=422, detail="sampling_minutes must be 5, 15, or 30.")
    selected_strikes = strikes or []
    if len(selected_strikes) > 21 or not all(math.isfinite(value) for value in selected_strikes):
        raise HTTPException(status_code=422, detail="Provide at most 21 finite strikes.")
    if trading_date is not None:
        day = trading_date
    else:
        today = now_ist().date()
        tomorrow = datetime.combine(today + timedelta(days=1), clock_time.min, tzinfo=IST)
        latest = session.scalar(
            select(FuturesSnapshot.timestamp)
            .where(FuturesSnapshot.symbol == symbol, FuturesSnapshot.timestamp < tomorrow)
            .order_by(FuturesSnapshot.timestamp.desc())
            .limit(1)
        )
        day = latest.astimezone(IST).date() if latest is not None else today
        if not trading_day_info(day)["is_trading_day"]:
            day = previous_trading_day(day)
    if not trading_day_info(day)["is_trading_day"]:
        return dict(oi_display_unit="lots", oi_conversion_issue_count=0, symbol=symbol,
                    trading_date=day.isoformat(), expiry=expiry.isoformat(), sampling_minutes=sampling_minutes,
                    market_session_status="closed", session_note=trading_day_info(day).get("description"),
                    futures=[], futures_latest=None, futures_closing=None, futures_history=[], futures_rolling=[],
                    options={"CE": {}, "PE": {}}, options_closing={"CE": {}, "PE": {}}, options_rolling={"CE": {}, "PE": {}})
    contracts = option_metadata(session, symbol, expiry, selected_strikes)
    if contracts:
        if any(row.get("lot_size") is None for row in contracts):
            sizes = {str(row.get("instrument_key")): valid_lot_size(row.get("lot_size"))
                     for row in client.option_contracts(contracts[0]["underlying_key"])
                     if str(row.get("expiry")) == expiry.isoformat()}
            for row in contracts:
                if row.get("lot_size") is None:
                    row["lot_size"] = sizes.get(row["instrument_key"])
        ensure_option_closes(session, client, contracts[0]["underlying_key"], expiry, day, contracts)
    futures_all = get_futures_daily_change_series(session, symbol, day, 1)
    session_start = datetime.combine(day, MARKET_OPEN, tzinfo=IST)
    futures = [point for point in futures_all
               if int((point.timestamp - session_start).total_seconds() // 60) % sampling_minutes == 0]
    futures_history = get_futures_history(session, symbol, day, sampling_minutes)
    futures_rolling = get_futures_rolling_series(session, symbol, day, sampling_minutes)
    options = get_options_daily_change_series(
        session, symbol, day, expiry, selected_strikes, sampling_minutes
    )
    options_rolling = {
        side: get_option_rolling_series(
            session, symbol, day, expiry, selected_strikes, side, sampling_minutes
        )
        for side in ("CE", "PE")
    }
    futures_payload = [with_oi_lots(point) for point in futures]
    futures_closing = closing_state(
        session, futures_all[-1].instrument_key, day, futures_all[-1].lot_size,
    ) if futures_all else None
    history_payload = [with_oi_lots(point) for point in futures_history]
    rolling_payload = [with_oi_lots(point) for point in futures_rolling]
    verified_sizes = {row["instrument_key"]: row.get("lot_size") for row in contracts}
    def option_point(point):
        from dataclasses import asdict
        values = asdict(point)
        if values.get("lot_size") is None:
            values["lot_size"] = verified_sizes.get(values.get("instrument_key"))
        return with_oi_lots(values)
    options_payload = {
        side: {format(strike.normalize(), "f"): [option_point(point) for point in points] for strike, points in series.items()}
        for side, series in options.items()
    }
    option_rolling_payload = {
        side: {format(strike.normalize(), "f"): [with_oi_lots(point) for point in points] for strike, points in series.items()}
        for side, series in options_rolling.items()
    }
    all_points = futures_payload + history_payload + rolling_payload
    all_points += [point for collection in (options_payload, option_rolling_payload) for series in collection.values() for points in series.values() for point in points]
    return {
        "oi_display_unit": "lots",
        "oi_conversion_issue_count": sum(len(point["oi_lot_issues"]) for point in all_points),
        "symbol": symbol,
        "trading_date": day.isoformat(),
        "expiry": expiry.isoformat(),
        "sampling_minutes": sampling_minutes,
        "futures": jsonable_encoder(futures_payload),
        "futures_latest": jsonable_encoder(with_oi_lots(futures_all[-1])) if futures_all else None,
        "futures_closing": jsonable_encoder(futures_closing),
        "futures_history": jsonable_encoder(history_payload),
        "futures_rolling": jsonable_encoder(rolling_payload),
        "options": jsonable_encoder(options_payload),
        "options_closing": jsonable_encoder(option_closing_states(session, contracts, day)),
        "options_rolling": jsonable_encoder(option_rolling_payload),
    }


@app.post("/api/capture", dependencies=[Depends(require_dashboard_login)])
def capture_live_snapshot(
    request: CaptureRequest,
    client: Annotated[UpstoxClient, Depends(get_upstox_client)],
) -> dict:
    refresh_market_calendar(client)
    instrument = _instrument(request.kind, request.symbol)
    moment = now_ist()
    if not is_collection_session(moment):
        raise HTTPException(status_code=409, detail="Live capture is available only during the market session.")
    add_tracked_target(request.kind, instrument["symbol"])
    collector = MarketSnapshotCollector(client, _derivative_instruments(int(time.time() // (6 * 60 * 60))), 5)
    result = (
        collector.collect_index(instrument["symbol"], moment)
        if request.kind == "index"
        else collector.collect_symbol(instrument["symbol"], moment)
    )
    return {
        "symbol": result.symbol,
        "timestamp": result.timestamp.isoformat(),
        "futures_rows": result.futures_rows,
        "option_rows": result.option_rows,
    }


@app.post("/api/backfill/today", dependencies=[Depends(require_dashboard_login)])
def backfill_today(
    request: BackfillRequest,
    client: Annotated[UpstoxClient, Depends(get_upstox_client)],
) -> dict:
    """Fill today's missing 5-minute candles from Upstox into PostgreSQL."""
    refresh_market_calendar(client)
    moment = now_ist()
    info = trading_day_info(moment.date())
    if not info["is_trading_day"] or (info["start"] is not None and moment < info["start"]) or moment.time().replace(tzinfo=None) < MARKET_OPEN:
        raise HTTPException(status_code=409, detail="Today's history pull is available only after open on an exchange trading day.")
    if request.strikes not in (3, 5, 7):
        raise HTTPException(status_code=422, detail="strikes must be 3, 5, or 7.")
    instrument = _instrument(request.kind, request.symbol)
    contracts = client.option_contracts(instrument["instrument_key"])
    if request.expiry.isoformat() not in available_expiries(contracts):
        raise HTTPException(status_code=422, detail="Expiry is not currently available for this instrument.")
    backfill = BackfillService(
        client,
        _derivative_instruments(int(time.time() // (6 * 60 * 60))),
        interval_minutes=5,
    )
    try:
        result = (
            backfill.backfill_index(instrument["symbol"], moment, request.expiry.isoformat(), request.strikes)
            if request.kind == "index"
            else backfill.backfill_symbol(instrument["symbol"], moment, request.expiry.isoformat(), request.strikes)
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "symbol": result.symbol,
        "trading_date": moment.astimezone(IST).date().isoformat(),
        "attempted_missing_slots": result.missing_times,
        "futures_rows": result.futures_rows,
        "option_rows": result.option_rows,
    }
