from __future__ import annotations

from typing import Any

import pandas as pd

from api.upstox_client import UpstoxError


COLUMNS = [
    "strike_price",
    "call_oi",
    "call_daily_change_oi",
    "call_ltp",
    "put_ltp",
    "put_oi",
    "put_daily_change_oi",
]


def _value(option: Any, field: str) -> float | None:
    market = option.get("market_data") if isinstance(option, dict) else None
    value = market.get(field) if isinstance(market, dict) else None
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _daily_change_oi(option: Any) -> float | None:
    oi, previous_close_oi = _value(option, "oi"), _value(option, "prev_oi")
    return None if oi is None or previous_close_oi is None else oi - previous_close_oi


def to_dataframe(chain: list[dict[str, Any]]) -> pd.DataFrame:
    rows = []
    for item in chain:
        try:
            strike = float(item["strike_price"])
        except (KeyError, TypeError, ValueError):
            continue
        call, put = item.get("call_options"), item.get("put_options")
        rows.append(
            {
                "strike_price": strike,
                "call_oi": _value(call, "oi"),
                "call_daily_change_oi": _daily_change_oi(call),
                "call_ltp": _value(call, "ltp"),
                "put_ltp": _value(put, "ltp"),
                "put_oi": _value(put, "oi"),
                "put_daily_change_oi": _daily_change_oi(put),
            }
        )
    frame = pd.DataFrame(rows, columns=COLUMNS)
    if frame.empty:
        raise UpstoxError("The option chain contained no valid strike data.")
    return frame.sort_values("strike_price").drop_duplicates("strike_price")


def select_around_atm(
    frame: pd.DataFrame, spot: float, each_side: int
) -> tuple[pd.DataFrame, float]:
    ordered = frame.sort_values("strike_price").reset_index(drop=True)
    atm_index = int((ordered["strike_price"] - spot).abs().idxmin())
    selected = ordered.iloc[
        max(0, atm_index - each_side) : min(len(ordered), atm_index + each_side + 1)
    ].copy()
    return selected, float(ordered.loc[atm_index, "strike_price"])


def summary(frame: pd.DataFrame) -> dict[str, float | None]:
    metric_columns = ["call_oi", "call_daily_change_oi", "put_oi", "put_daily_change_oi"]
    totals = {column: float(frame[column].fillna(0).sum()) for column in metric_columns}

    def ratio(numerator: float, denominator: float) -> float | None:
        return None if denominator == 0 else numerator / denominator

    def max_strike(column: str) -> float | None:
        valid = frame.dropna(subset=[column])
        return None if valid.empty else float(valid.loc[valid[column].idxmax(), "strike_price"])

    return {
        **totals,
        "pcr_oi": ratio(totals["put_oi"], totals["call_oi"]),
        "pcr_change_oi": ratio(
            totals["put_daily_change_oi"], totals["call_daily_change_oi"]
        ),
        "max_call_oi_strike": max_strike("call_oi"),
        "max_put_oi_strike": max_strike("put_oi"),
        "max_call_change_strike": max_strike("call_daily_change_oi"),
        "max_put_change_strike": max_strike("put_daily_change_oi"),
    }
