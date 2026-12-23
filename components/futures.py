from __future__ import annotations

import html

import streamlit as st

from services.historical_oi import FuturesDailyChangePoint
from utils.helpers import indian_number


def _price(value: object, *, signed: bool = False) -> str:
    if value is None:
        return "-"
    sign = "+" if signed and float(value) > 0 else ""
    return f"{sign}{float(value):,.2f}"


def _number(value: int | None, *, signed: bool = False) -> str:
    if value is None:
        return "-"
    sign = "+" if signed and value > 0 else ""
    return f"{sign}{indian_number(value)}"


def render_futures_summary(point: FuturesDailyChangePoint | None) -> None:
    if point is None:
        st.markdown(
            '<section class="futures-summary empty"><div class="futures-kicker">FUTURES CURRENT STATE</div><strong>NO FUTURES SNAPSHOT</strong><small>No stored data for this selection yet. Snapshots arrive every 5 minutes during market hours.</small></section>',
            unsafe_allow_html=True,
        )
        return
    cards = [
        ("SPOT", _price(point.spot_price)),
        ("FUTURES", _price(point.futures_price)),
        ("PREMIUM / DISCOUNT", _price(point.futures_premium, signed=True)),
        ("FUTURES OI", _number(point.futures_oi)),
        ("DAILY CHANGE OI", _number(point.futures_daily_change_oi, signed=True)),
        ("VOLUME", _number(point.futures_volume)),
        ("EXPIRY", point.expiry.isoformat()),
        ("UPDATED", point.timestamp.strftime("%I:%M %p IST")),
    ]
    metrics = "".join(f"<div><span>{html.escape(label)}</span><b>{html.escape(value)}</b></div>" for label, value in cards)
    st.markdown(
        f'<section class="futures-summary"><div class="futures-kicker">FUTURES CURRENT STATE</div><strong class="trend-muted">DAILY CHANGE OI</strong><div class="futures-metrics">{metrics}</div><small>Daily Change OI is exchange/previous-close based, not a 5-minute OI delta.</small></section>',
        unsafe_allow_html=True,
    )
