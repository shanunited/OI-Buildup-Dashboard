from __future__ import annotations

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from services.historical_oi import FuturesHistoryPoint


def futures_history_chart(symbol: str, points: list[FuturesHistoryPoint], window_label: str) -> go.Figure:
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    times = [point.timestamp for point in points]
    custom = [[
        point.futures_oi,
        point.price_change,
        point.price_change_percent,
        point.oi_change,
        point.oi_change_percent,
        point.futures_volume,
        point.classification,
    ] for point in points]
    fig.add_trace(go.Scatter(
        x=times, y=[point.futures_price for point in points], name="Futures Price",
        mode="lines+markers", line=dict(color="#58a6ff", width=2.4), marker=dict(size=5),
        customdata=custom,
        hovertemplate=("Time: %{x|%I:%M %p}<br>Futures Price: ₹%{y:,.2f}<br>Futures OI: %{customdata[0]:,.0f}<br>"
                       f"Price Δ ({window_label}): " + "%{customdata[1]:+,.2f}<br>Price Δ%: %{customdata[2]:+,.2f}%<br>"
                       f"OI Δ ({window_label}): " + "%{customdata[3]:+,.0f}<br>OI Δ%: %{customdata[4]:+,.2f}%<br>"
                       "Volume: %{customdata[5]:,.0f}<br>Classification: %{customdata[6]}<extra></extra>"),
    ), secondary_y=False)
    fig.add_trace(go.Scatter(
        x=times, y=[point.futures_oi for point in points], name="Futures OI",
        mode="lines+markers", line=dict(color="#a78bfa", width=2), marker=dict(size=4),
        customdata=custom,
        hovertemplate="Time: %{x|%I:%M %p}<br>Futures OI: %{y:,.0f}<br>Classification: %{customdata[6]}<extra></extra>",
    ), secondary_y=True)
    regime_x, regime_y, regime_text = [], [], []
    previous = None
    for point in points:
        if point.classification != previous and point.classification not in {"Insufficient historical data", "No Clear Buildup"}:
            regime_x.append(point.timestamp)
            regime_y.append(point.futures_price)
            regime_text.append(point.classification)
        previous = point.classification
    if regime_x:
        fig.add_trace(go.Scatter(x=regime_x, y=regime_y, text=regime_text, name="Regime change", mode="markers", marker=dict(symbol="diamond", color="#f5b942", size=8), hovertemplate="%{x|%I:%M %p}<br>%{text}<extra></extra>"), secondary_y=False)
    fig.update_layout(
        title=dict(text=f"{symbol} FUTURES — PRICE & OPEN INTEREST", x=.03, font=dict(size=13)),
        template="plotly_dark", height=330, paper_bgcolor="#111827", plot_bgcolor="#111827",
        margin=dict(l=45, r=45, t=55, b=35), hovermode="x unified",
        legend=dict(orientation="h", y=1.13, x=1, xanchor="right"),
        font=dict(color="#9ca3af", size=10),
        xaxis=dict(gridcolor="#263244", title=None),
    )
    fig.update_yaxes(title_text="Price", gridcolor="#263244", secondary_y=False)
    fig.update_yaxes(title_text="Open Interest", gridcolor="#263244", secondary_y=True)
    return fig
