from __future__ import annotations

import html

import streamlit as st

from services.historical_oi import FuturesDailyChangePoint, OptionDailyChangePoint
from utils.helpers import indian_number


def _latest_option(series: dict) -> OptionDailyChangePoint | None:
    points = [point for values in series.values() for point in values if point.daily_change_oi is not None]
    return max(points, key=lambda point: point.timestamp) if points else None


def _value(value: object, *, signed: bool = False) -> str:
    if value is None:
        return "-"
    try:
        number = int(value)
    except (TypeError, ValueError):
        return str(value)
    prefix = "+" if signed and number > 0 else ""
    return f"{prefix}{indian_number(number)}"


def render_current_daily_snapshot(
    futures: FuturesDailyChangePoint | None,
    calls: dict,
    puts: dict,
) -> None:
    call = _latest_option(calls)
    put = _latest_option(puts)
    cards = []
    if futures is None:
        cards.append("<div><span>FUTURES</span><b>Daily Change OI unavailable</b><small>Waiting for a valid snapshot.</small></div>")
    else:
        cards.append(
            "<div>"
            "<span>FUTURES</span>"
            f"<b>{html.escape(_value(futures.futures_daily_change_oi, signed=True))}</b>"
            f"<small>{futures.timestamp.strftime('%I:%M %p IST')} | OI {_value(futures.futures_oi)} | Vol {_value(futures.futures_volume)}</small>"
            "</div>"
        )
    for title, point in (("ATM CALL", call), ("ATM PUT", put)):
        if point is None:
            cards.append(f"<div><span>{html.escape(title)}</span><b>Daily Change OI unavailable</b><small>Waiting for exchange daily change data.</small></div>")
        else:
            cards.append(
                "<div>"
                f"<span>{html.escape(title)} - {point.strike_price:g} {html.escape(point.option_type)}</span>"
                f"<b>{html.escape(_value(point.daily_change_oi, signed=True))}</b>"
                f"<small>{point.timestamp.strftime('%I:%M %p IST')} | OI {_value(point.oi)} | Vol {_value(point.volume)}</small>"
                "</div>"
            )
    st.markdown(
        f'<section class="daily-snapshot"><div class="futures-kicker">LATEST DAILY CHANGE OI SNAPSHOT</div><div class="daily-snapshot-grid">{"".join(cards)}</div></section>',
        unsafe_allow_html=True,
    )
