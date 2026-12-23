from __future__ import annotations

import hashlib
import hmac
import os
from datetime import date
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from api.upstox_client import UpstoxClient, UpstoxError
from components.daily_snapshot import render_current_daily_snapshot
from components.futures import render_futures_summary
from components.futures_time_charts import futures_oi_time_chart, futures_price_time_chart, spot_price_time_chart
from components.header import render_header
from components.metric_cards import render_market_cards
from components.oi_time_charts import futures_daily_change_oi_time_chart, option_daily_change_oi_time_chart
from components.option_table import render_option_table
from components.sidebar import CHART_SAMPLING, RANGES, REFRESH_RATES, render_brand, render_footer
from database.connection import create_schema, session_scope
from services.historical_oi import (
    FuturesDailyChangePoint,
    get_futures_daily_change_series,
    get_options_daily_change_series,
)
from services.instruments import INDEX_INSTRUMENTS, download_derivative_instruments, download_nse_instruments, fno_stocks, stock_label
from services.market_session import is_collection_session, now_ist
from services.oi_analysis import select_around_atm, to_dataframe
from services.option_chain import available_expiries
from services.snapshot_collector import MarketSnapshotCollector
from services.tracked_targets import add_tracked_target
from utils.helpers import updated_at


load_dotenv()
create_schema()
st.set_page_config(page_title="OI Analytics", page_icon="OI", layout="wide", initial_sidebar_state="expanded")
css_path = Path(__file__).resolve().parent / "styles" / "dashboard.css"
futures_css_path = Path(__file__).resolve().parent / "styles" / "futures.css"
st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}{futures_css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

def _password_matches(password: str) -> bool:
    salt = os.getenv("DASHBOARD_PASSWORD_SALT", "").strip()
    expected_hash = os.getenv("DASHBOARD_PASSWORD_HASH", "").strip()
    try:
        derived_hash = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), 600_000
        ).hex()
    except ValueError:
        return False
    return hmac.compare_digest(derived_hash, expected_hash)


def require_login() -> None:
    configured_username = os.getenv("DASHBOARD_USERNAME", "").strip()
    if not configured_username or not os.getenv("DASHBOARD_PASSWORD_SALT") or not os.getenv("DASHBOARD_PASSWORD_HASH"):
        st.error("Dashboard login is not configured. Set the DASHBOARD_* variables in .env.")
        st.stop()
    if st.session_state.get("dashboard_authenticated", False):
        with st.sidebar:
            if st.button("Log out", key="dashboard_logout", width="stretch"):
                st.session_state["dashboard_authenticated"] = False
                st.rerun()
        return
    st.title("OI Analytics")
    st.caption("Sign in to access the dashboard.")
    with st.form("dashboard_login", clear_on_submit=True):
        username = st.text_input("Username", autocomplete="username")
        password = st.text_input("Password", type="password", autocomplete="current-password")
        submitted = st.form_submit_button("Sign in", type="primary", width="stretch")
    if submitted:
        if hmac.compare_digest(username, configured_username) and _password_matches(password):
            st.session_state["dashboard_authenticated"] = True
            st.rerun()
        st.error("Invalid username or password.")
    st.stop()


require_login()


@st.cache_data(ttl=6 * 60 * 60, show_spinner="Loading F&O instruments...")
def cached_fno_stocks() -> list[dict[str, str]]:
    return fno_stocks(download_nse_instruments())


@st.cache_data(ttl=6 * 60 * 60, show_spinner="Loading derivative instruments...")
def cached_derivative_instruments() -> list[dict]:
    return download_derivative_instruments()


@st.cache_data(ttl=15 * 60, show_spinner=False)
def cached_contracts(token: str, instrument_key: str) -> list[dict]:
    return UpstoxClient(token).option_contracts(instrument_key)


@st.cache_data(ttl=30, show_spinner=False)
def cached_futures_daily_change(symbol: str, trading_date: date, sampling_minutes: int) -> list[FuturesDailyChangePoint]:
    with session_scope() as session:
        return get_futures_daily_change_series(session, symbol, trading_date, sampling_minutes)


@st.cache_data(ttl=30, show_spinner=False)
def cached_options_daily_change(symbol: str, trading_date: date, expiry_date: date, strikes: tuple[float, ...], sampling_minutes: int) -> dict:
    with session_scope() as session:
        return get_options_daily_change_series(session, symbol, trading_date, expiry_date, list(strikes), sampling_minutes)


token = os.getenv("UPSTOX_ACCESS_TOKEN", "").strip()
if not token:
    st.error("UPSTOX_ACCESS_TOKEN is missing. Add it to .env and restart Streamlit.")
    st.stop()


def refresh_selected_data(instrument_type: str, name: str) -> None:
    """Capture one live snapshot for the current selection during market hours."""
    moment = now_ist()
    if not is_collection_session(moment):
        st.session_state["refresh_error"] = (
            "Live capture is available only on weekdays from 09:15 to 15:30 IST. "
            "The background collector will resume at the next market open."
        )
        return
    kind = "index" if instrument_type == "Index" else "stock"
    try:
        with st.spinner(f"Capturing live data for {name}..."):
            add_tracked_target(kind, name)
            client = UpstoxClient(token)
            instruments = cached_derivative_instruments()
            collector = MarketSnapshotCollector(client, instruments, interval_minutes=5)
            result = (
                collector.collect_index(name, moment)
                if kind == "index"
                else collector.collect_symbol(name, moment)
            )
        cached_futures_daily_change.clear()
        cached_options_daily_change.clear()
        st.session_state["refresh_notice"] = (
            f"Captured {result.symbol}: {result.futures_rows} futures and "
            f"{result.option_rows} option records. The collector will refresh it every 5 minutes."
        )
    except Exception as exc:
        st.session_state["refresh_error"] = f"Could not capture {name}: {exc}"


with st.sidebar:
    render_brand()
    instrument_type = st.radio("Instrument Type", ["Index", "Stock"], horizontal=True)
    try:
        if instrument_type == "Index":
            instrument_name = st.selectbox("Select Instrument", list(INDEX_INSTRUMENTS))
            instrument_key = INDEX_INSTRUMENTS[instrument_name]
            full_name = instrument_name
        else:
            stocks = cached_fno_stocks()
            selected = st.selectbox("Select Instrument", stocks, format_func=stock_label)
            instrument_name, instrument_key = selected["symbol"], selected["instrument_key"]
            full_name = selected["name"]
        contracts = cached_contracts(token, instrument_key)
        expiries = available_expiries(contracts)
        if not expiries:
            raise UpstoxError("No current option expiry is available for this instrument.")
        expiry = st.selectbox("Expiry", expiries)
    except UpstoxError as exc:
        st.error(str(exc))
        st.stop()
    range_label = st.selectbox("View Range", list(RANGES), index=1)
    strike_count = RANGES[range_label]
    each_side = strike_count // 2
    sampling_label = st.selectbox("Chart Sampling", list(CHART_SAMPLING), index=0)
    sampling_minutes = CHART_SAMPLING[sampling_label]
    refresh_label = st.selectbox("Auto Refresh", list(REFRESH_RATES), index=0)
    refresh_seconds = REFRESH_RATES[refresh_label]
    market_is_open = is_collection_session(now_ist())
    if st.button(
        "Capture live data", type="primary", width="stretch", key="sidebar_refresh",
        disabled=not market_is_open,
    ):
        refresh_selected_data(instrument_type, instrument_name)
        st.rerun()
    if not market_is_open:
        st.caption("Market closed. Live capture resumes at 09:15 IST on the next weekday.")
    if st.button("Reload dashboard", width="stretch", key="sidebar_reload"):
        st.rerun()
    render_footer()


if notice := st.session_state.pop("refresh_notice", None):
    st.success(notice)
if error := st.session_state.pop("refresh_error", None):
    st.error(error)


def _has_daily_change(points: list) -> bool:
    return any(getattr(point, "daily_change_oi", getattr(point, "futures_daily_change_oi", None)) is not None for point in points)


def render_terminal() -> None:
    try:
        with st.spinner("Fetching live option data..."):
            client = UpstoxClient(token)
            spot = client.ltp(instrument_key)
            frame, atm = select_around_atm(to_dataframe(client.option_chain(instrument_key, expiry)), spot, each_side)
    except UpstoxError as exc:
        st.error(str(exc))
        return

    timestamp = updated_at().split(", ", 1)[-1].replace(" IST", "")
    matching = [item for item in contracts if str(item.get("expiry")) == expiry]
    expiry_kind = "Weekly" if any(item.get("weekly") for item in matching) else "Monthly"
    strikes = frame["strike_price"].sort_values().drop_duplicates()
    interval = float(strikes.diff().dropna().median()) if len(strikes) > 1 else None
    trading_date = now_ist().date()
    expiry_date = date.fromisoformat(expiry)
    selected_strikes = tuple(float(value) for value in strikes.tolist())

    top_left, top_right = st.columns([8, 1.4], vertical_alignment="center")
    with top_left:
        render_header(full_name, timestamp)
    with top_right:
        if st.button(
            "Capture now", width="stretch", key="header_refresh",
            disabled=not is_collection_session(now_ist()),
        ):
            refresh_selected_data(instrument_type, instrument_name)
            st.rerun()

    render_market_cards(instrument_name, full_name, spot, atm, expiry, expiry_kind, interval, timestamp)

    try:
        futures_daily = cached_futures_daily_change(instrument_name, trading_date, sampling_minutes)
        options_daily = cached_options_daily_change(instrument_name, trading_date, expiry_date, selected_strikes, sampling_minutes)
    except Exception as exc:
        futures_daily = []
        options_daily = {"CE": {}, "PE": {}}
        st.warning(f"Daily Change OI history is temporarily unavailable: {exc}")

    latest_futures = futures_daily[-1] if futures_daily else None
    render_futures_summary(latest_futures)
    render_current_daily_snapshot(latest_futures, options_daily.get("CE", {}), options_daily.get("PE", {}))

    if futures_daily:
        spot_col, futures_price_col, futures_oi_col = st.columns(3, gap="small")
        with spot_col:
            st.plotly_chart(spot_price_time_chart(futures_daily), width="stretch", config={"displayModeBar": True, "scrollZoom": True})
        with futures_price_col:
            st.plotly_chart(futures_price_time_chart(futures_daily), width="stretch", config={"displayModeBar": True, "scrollZoom": True})
        with futures_oi_col:
            st.plotly_chart(futures_oi_time_chart(futures_daily), width="stretch", config={"displayModeBar": True, "scrollZoom": True})
    else:
        st.info("Futures price/OI history unavailable. Start the collector to store futures snapshots.")

    if _has_daily_change(futures_daily):
        st.plotly_chart(futures_daily_change_oi_time_chart(futures_daily), width="stretch", config={"displayModeBar": True, "scrollZoom": True})
    else:
        st.info("Futures Daily Change OI unavailable. It will remain blank until a reliable previous trading-day futures close exists in PostgreSQL.")

    time_columns = st.columns(2, gap="small")
    call_series = options_daily.get("CE", {})
    put_series = options_daily.get("PE", {})
    with time_columns[0]:
        if any(_has_daily_change(points) for points in call_series.values()):
            st.plotly_chart(option_daily_change_oi_time_chart(call_series, "CE", atm), width="stretch", config={"displayModeBar": True, "scrollZoom": True})
        else:
            st.info("Call Daily Change OI unavailable for the selected strikes.")
    with time_columns[1]:
        if any(_has_daily_change(points) for points in put_series.values()):
            st.plotly_chart(option_daily_change_oi_time_chart(put_series, "PE", atm), width="stretch", config={"displayModeBar": True, "scrollZoom": True})
        else:
            st.info("Put Daily Change OI unavailable for the selected strikes.")

    render_option_table(frame, atm, each_side)
    st.caption("Main Change OI charts plot stored Daily Change OI. The app does not calculate current OI minus previous 5-minute OI for the main metric.")


if refresh_seconds:
    @st.fragment(run_every=refresh_seconds)
    def auto_refreshing_terminal() -> None:
        render_terminal()
    auto_refreshing_terminal()
else:
    render_terminal()
