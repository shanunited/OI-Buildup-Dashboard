from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

CALL, PUT, ATM = "#27d17f", "#ff5567", "#f5b942"


def _layout(fig: go.Figure, title: str, atm: float) -> go.Figure:
    fig.update_layout(title=dict(text=title, font=dict(size=13, color="#eef2ff"), x=0.04), template="plotly_dark", barmode="group", height=270, paper_bgcolor="#111827", plot_bgcolor="#111827", font=dict(color="#9ca3af", size=10), margin=dict(l=42, r=12, t=48, b=35), hovermode="x unified", legend=dict(orientation="h", y=1.12, x=0.98, xanchor="right"), xaxis=dict(title=None, gridcolor="#263244", tickformat=",.0f"), yaxis=dict(title=None, gridcolor="#263244", zerolinecolor="#7c8799"))
    fig.add_vline(x=atm, line_color=ATM, line_dash="dot", line_width=2)
    fig.add_annotation(x=atm, y=0, yref="paper", text="ATM", showarrow=False, yshift=-25, font=dict(color=ATM, size=10))
    return fig


def change_oi_chart(frame: pd.DataFrame, atm: float, each_side: int = 3) -> go.Figure:
    fig = go.Figure([go.Bar(x=frame.strike_price, y=frame.call_change_oi, name="CALL", marker_color=CALL), go.Bar(x=frame.strike_price, y=frame.put_change_oi, name="PUT", marker_color=PUT)])
    fig.add_hline(y=0, line_color="#94a3b8", line_width=1)
    return _layout(fig, f"CHANGE IN OI (ATM ±{each_side})", atm)


def oi_chart(frame: pd.DataFrame, atm: float, each_side: int = 3) -> go.Figure:
    fig = go.Figure([go.Bar(x=frame.strike_price, y=frame.call_oi, name="CALL", marker_color=CALL), go.Bar(x=frame.strike_price, y=frame.put_oi, name="PUT", marker_color=PUT)])
    return _layout(fig, f"OPEN INTEREST (ATM ±{each_side})", atm)


def price_chart(frame: pd.DataFrame, atm: float, each_side: int = 3) -> go.Figure:
    fig = go.Figure([go.Scatter(x=frame.strike_price, y=frame.call_ltp, name="CALL", line=dict(color=CALL, width=2), marker=dict(size=6), mode="lines+markers"), go.Scatter(x=frame.strike_price, y=frame.put_ltp, name="PUT", line=dict(color=PUT, width=2), marker=dict(size=6), mode="lines+markers")])
    return _layout(fig, f"OPTION PRICE (LTP) (ATM ±{each_side})", atm)
