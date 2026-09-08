from __future__ import annotations

from decimal import Decimal

import plotly.graph_objects as go

from services.historical_oi import FuturesDailyChangePoint, OptionDailyChangePoint


COLORS = ["#58a6ff", "#27d17f", "#f5b942", "#ff5567", "#a78bfa", "#22d3ee", "#fb923c"]


def _layout(fig: go.Figure, title: str, height: int) -> go.Figure:
    fig.add_hline(y=0, line_color="#94a3b8", line_width=1.2)
    fig.update_layout(
        title=dict(text=title, x=0.03, font=dict(size=13, color="#eef2ff")),
        template="plotly_dark",
        height=height,
        paper_bgcolor="#111827",
        plot_bgcolor="#111827",
        margin=dict(l=55, r=20, t=52, b=36),
        hovermode="x unified",
        legend=dict(orientation="h", y=1.12, x=1, xanchor="right"),
        font=dict(color="#9ca3af", size=10),
        xaxis=dict(title=None, gridcolor="#263244"),
        yaxis=dict(title="Daily Change in OI", gridcolor="#263244", zerolinecolor="#94a3b8"),
    )
    return fig


def futures_daily_change_oi_time_chart(points: list[FuturesDailyChangePoint]) -> go.Figure:
    custom = [[
        point.futures_oi,
        point.futures_price,
        point.spot_price,
        point.futures_premium,
        point.futures_volume,
    ] for point in points]
    fig = go.Figure(go.Scatter(
        x=[point.timestamp for point in points],
        y=[point.futures_daily_change_oi for point in points],
        mode="lines+markers",
        name="Futures Daily Change OI",
        line=dict(color="#f5b942", width=2.8),
        marker=dict(size=6),
        customdata=custom,
        hovertemplate=(
            "Time: %{x|%I:%M %p IST}<br>"
            "Futures OI: %{customdata[0]:,.0f}<br>"
            "Daily Change in OI: %{y:+,.0f}<br>"
            "Futures Price: Rs %{customdata[1]:,.2f}<br>"
            "Spot: Rs %{customdata[2]:,.2f}<br>"
            "Futures Premium: Rs %{customdata[3]:+,.2f}<br>"
            "Volume: %{customdata[4]:,.0f}<extra></extra>"
        ),
    ))
    return _layout(fig, "FUTURES DAILY CHANGE IN OI vs TIME", 410)


def option_daily_change_oi_time_chart(
    series: dict[Decimal, list[OptionDailyChangePoint]],
    option_type: str,
    atm: float,
) -> go.Figure:
    fig = go.Figure()
    side_name = "CALL" if option_type == "CE" else "PUT"
    for index, strike in enumerate(sorted(series)):
        points = [point for point in series[strike] if point.daily_change_oi is not None]
        if not points:
            continue
        is_atm = float(strike) == float(atm)
        label = f"{strike:g} {option_type}" + (" (ATM)" if is_atm else "")
        custom = [[
            point.oi,
            point.ltp,
            point.previous_snapshot_ltp,
            point.price_change_since_previous_snapshot,
            point.volume,
            label,
        ] for point in points]
        fig.add_trace(go.Scatter(
            x=[point.timestamp for point in points],
            y=[point.daily_change_oi for point in points],
            mode="lines+markers",
            name=label,
            line=dict(color=COLORS[index % len(COLORS)], width=3.4 if is_atm else 2),
            marker=dict(size=7 if is_atm else 5),
            customdata=custom,
            hovertemplate=(
                "Time: %{x|%I:%M %p IST}<br>"
                "Strike: %{customdata[5]}<br>"
                "Current OI: %{customdata[0]:,.0f}<br>"
                "Daily Change in OI: %{y:+,.0f}<br>"
                "LTP: Rs %{customdata[1]:,.2f}<br>"
                "Previous Snapshot LTP: Rs %{customdata[2]:,.2f}<br>"
                "Price Change since Previous Snapshot: Rs %{customdata[3]:+,.2f}<br>"
                "Volume: %{customdata[4]:,.0f}<extra></extra>"
            ),
        ))
    return _layout(fig, f"{side_name} DAILY CHANGE IN OI vs TIME", 360)
