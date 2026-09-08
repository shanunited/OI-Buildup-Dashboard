from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from utils.helpers import indian_number


def _number(value: float | None, decimals: int = 0) -> str:
    if value is None or pd.isna(value):
        return "-"
    return f"{value:,.{decimals}f}" if decimals else indian_number(value)


def _change(value: float | None) -> str:
    if value is None or pd.isna(value):
        return '<span class="no-data">-</span>'
    css = "positive" if value > 0 else "negative" if value < 0 else "neutral"
    return f'<span class="{css}">{value:+,.0f}</span>'


def render_option_table(frame: pd.DataFrame, atm: float, each_side: int) -> None:
    rows = []
    for row in frame.itertuples(index=False):
        is_atm = float(row.strike_price) == atm
        strike = f"{row.strike_price:,.0f}"
        if is_atm:
            strike += ' <span class="atm-badge">ATM</span>'
        rows.append(
            f'<tr class="{"atm-row" if is_atm else ""}">'
            f'<td>{_number(row.call_oi)}</td><td>{_change(row.call_daily_change_oi)}</td>'
            f'<td>{_number(row.call_ltp, 2)}</td><td class="strike">{strike}</td>'
            f'<td>{_number(row.put_ltp, 2)}</td><td>{_change(row.put_daily_change_oi)}</td>'
            f'<td>{_number(row.put_oi)}</td></tr>'
        )
    strike_count = each_side * 2 + 1
    title = html.escape(f"{strike_count} STRIKES OPTION DATA")
    st.markdown(
        f"""
        <section class="terminal-panel option-panel">
          <div class="panel-title">{title}</div>
          <table class="option-chain">
            <thead><tr>
              <th class="call-head">CALL OI</th><th class="call-head">CALL DAY CHG OI</th>
              <th class="call-head">CALL LTP</th><th class="strike-head">STRIKE</th>
              <th class="put-head">PUT LTP</th><th class="put-head">PUT DAY CHG OI</th>
              <th class="put-head">PUT OI</th>
            </tr></thead><tbody>{''.join(rows)}</tbody>
          </table>
        </section>
        """,
        unsafe_allow_html=True,
    )
