from __future__ import annotations

import html
from typing import Any

import pandas as pd
import streamlit as st

from utils.helpers import decimal, indian_number


def _card(label: str, value: str, css: str = "") -> str:
    return f'<div class="metric-card {css}"><span>{html.escape(label)}</span><strong>{html.escape(value)}</strong></div>'


def render_summary(values: dict[str, float | None]) -> None:
    cards = [
        _card("TOTAL CALL OI", indian_number(values["call_oi"]), "call-card"),
        _card("TOTAL PUT OI", indian_number(values["put_oi"]), "put-card"),
        _card("TOTAL CALL CHG OI", indian_number(values["call_change_oi"]), "call-card"),
        _card("TOTAL PUT CHG OI", indian_number(values["put_change_oi"]), "put-card"),
        _card("PCR (OI)", decimal(values["pcr_oi"])),
        _card("PCR (CHG OI)", decimal(values["pcr_change_oi"])),
    ]
    st.markdown(f'<div class="metric-grid six">{"".join(cards)}</div>', unsafe_allow_html=True)


def _max_value(frame: pd.DataFrame, column: str) -> tuple[float | None, float | None]:
    valid = frame.dropna(subset=[column])
    if valid.empty:
        return None, None
    row = valid.loc[valid[column].idxmax()]
    return float(row["strike_price"]), float(row[column])


def render_important_strikes(frame: pd.DataFrame) -> None:
    definitions: list[tuple[str, str, str]] = [
        ("MAX CALL OI", "call_oi", "call-card"), ("MAX PUT OI", "put_oi", "put-card"),
        ("MAX CALL CHANGE OI", "call_change_oi", "call-card"),
        ("MAX PUT CHANGE OI", "put_change_oi", "put-card"),
    ]
    cards = []
    for label, column, css in definitions:
        strike, value = _max_value(frame, column)
        shown = "—" if strike is None else f"{strike:,.0f} ({value:+,.0f})" if "change" in column else f"{strike:,.0f} ({indian_number(value)})"
        cards.append(_card(label, shown, css))
    st.markdown(f'<div class="metric-grid four important">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_market_cards(instrument: str, full_name: str, spot: float, atm: float, expiry: str, expiry_kind: str, interval: float | None, timestamp: str) -> None:
    expiry_display = pd.Timestamp(expiry).strftime("%d %b %Y").upper()
    items: list[tuple[str, str, str]] = [
        ("SPOT PRICE", f"{spot:,.2f}", "Live market price"),
        ("ATM STRIKE", f"{atm:,.0f}", "ATM"),
        ("EXPIRY", expiry_display, expiry_kind),
        ("STRIKE INTERVAL", "—" if interval is None else f"{interval:,.0f}", "Points"),
        ("INSTRUMENT", instrument, full_name),
        ("LAST UPDATED", timestamp, "IST"),
    ]
    cards = ''.join(f'<div class="info-card"><span>{html.escape(a)}</span><strong>{html.escape(b)}</strong><small>{html.escape(c)}</small></div>' for a,b,c in items)
    st.markdown(f'<div class="market-grid">{cards}</div>', unsafe_allow_html=True)
