from __future__ import annotations

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from services.historical_oi import FuturesDailyChangePoint


def _layout(fig: go.Figure, title: str, primary_title: str) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, x=0.03, font=dict(size=12, color="#eef2ff")),
        template="plotly_dark",
        height=285,
        paper_bgcolor="#111827",
        plot_bgcolor="#111827",
        margin=dict(l=44, r=36, t=48, b=34),
        hovermode="x unified",
        legend=dict(orientation="h", y=1.16, x=1, xanchor="right", font=dict(size=9)),
        font=dict(color="#9ca3af", size=10),
        xaxis=dict(title=None, gridcolor="#263244"),
    )
    fig.update_yaxes(title_text=primary_title, gridcolor="#263244", secondary_y=False)
    fig.update_yaxes(title_text="Volume", gridcolor="#263244", showgrid=False, secondary_y=True)
    return fig


def spot_price_time_chart(points: list[FuturesDailyChangePoint]) -> go.Figure:
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    if any(point.spot_volume is not None for point in points):
        fig.add_trace(
            go.Bar(
                x=[point.timestamp for point in points],
                y=[point.spot_volume for point in points],
                name="Volume",
                marker_color="rgba(148,163,184,0.22)",
                hoverinfo="skip",
            ),
            secondary_y=True,
        )
    fig.add_trace(
        go.Scatter(
            x=[point.timestamp for point in points],
            y=[point.spot_price for point in points],
            mode="lines+markers",
            name="Spot",
            line=dict(color="#58a6ff", width=2.4),
            marker=dict(size=5),
            customdata=[[point.spot_volume] for point in points],
            hovertemplate="Time: %{x|%I:%M %p IST}<br>Spot Price: Rs %{y:,.2f}<br>Spot Volume: %{customdata[0]:,.0f}<extra></extra>",
        ),
        secondary_y=False,
    )
    return _layout(fig, "SPOT / CURRENT PRICE vs TIME", "Spot Price")


def futures_price_time_chart(points: list[FuturesDailyChangePoint]) -> go.Figure:
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    custom = [[point.futures_volume, point.futures_premium] for point in points]
    fig.add_trace(
        go.Bar(
            x=[point.timestamp for point in points],
            y=[point.futures_volume for point in points],
            name="Volume",
            marker_color="rgba(148,163,184,0.22)",
            hoverinfo="skip",
        ),
        secondary_y=True,
    )
    fig.add_trace(
        go.Scatter(
            x=[point.timestamp for point in points],
            y=[point.futures_price for point in points],
            mode="lines+markers",
            name="Futures",
            line=dict(color="#27d17f", width=2.5),
            marker=dict(size=5),
            customdata=custom,
            hovertemplate=(
                "Time: %{x|%I:%M %p IST}<br>"
                "Futures Price: Rs %{y:,.2f}<br>"
                "Futures Volume: %{customdata[0]:,.0f}<br>"
                "Premium / Discount: Rs %{customdata[1]:+,.2f}<extra></extra>"
            ),
        ),
        secondary_y=False,
    )
    return _layout(fig, "FUTURES PRICE vs TIME", "Futures Price")


def futures_oi_time_chart(points: list[FuturesDailyChangePoint]) -> go.Figure:
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    custom = [[point.futures_daily_change_oi, point.futures_price, point.futures_volume] for point in points]
    fig.add_trace(
        go.Bar(
            x=[point.timestamp for point in points],
            y=[point.futures_volume for point in points],
            name="Volume",
            marker_color="rgba(148,163,184,0.22)",
            hoverinfo="skip",
        ),
        secondary_y=True,
    )
    fig.add_trace(
        go.Scatter(
            x=[point.timestamp for point in points],
            y=[point.futures_oi for point in points],
            mode="lines+markers",
            name="Futures OI",
            line=dict(color="#a78bfa", width=2.5),
            marker=dict(size=5),
            customdata=custom,
            hovertemplate=(
                "Time: %{x|%I:%M %p IST}<br>"
                "Futures OI: %{y:,.0f}<br>"
                "Daily Change in OI: %{customdata[0]:+,.0f}<br>"
                "Futures Price: Rs %{customdata[1]:,.2f}<br>"
                "Volume: %{customdata[2]:,.0f}<extra></extra>"
            ),
        ),
        secondary_y=False,
    )
    return _layout(fig, "FUTURES OPEN INTEREST vs TIME", "Futures OI")
