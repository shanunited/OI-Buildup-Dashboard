from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class OptionPositioning:
    label: str
    price_direction: str | None
    oi_direction: str | None
    color: str


def _direction(value: int | float | Decimal | None) -> str | None:
    if value is None:
        return None
    if value > 0:
        return "up"
    if value < 0:
        return "down"
    return "flat"


def classify_option_positioning(
    price_change: int | float | Decimal | None,
    oi_change: int | float | Decimal | None,
    option_type: str,
) -> OptionPositioning:
    side = option_type.upper()
    if side not in {"CE", "PE"}:
        raise ValueError("option_type must be CE or PE.")
    price_direction = _direction(price_change)
    oi_direction = _direction(oi_change)
    side_name = "Call" if side == "CE" else "Put"
    if oi_direction is None:
        return OptionPositioning("Insufficient history", price_direction, oi_direction, "muted")
    if price_direction is None:
        label = "OI Addition" if oi_direction == "up" else "OI Reduction" if oi_direction == "down" else "No OI Change"
        return OptionPositioning(label, price_direction, oi_direction, "muted")
    labels = {
        ("up", "up"): (f"{side_name} Long Buildup", "green"),
        ("down", "up"): (f"Possible {side_name} Writing", "red"),
        ("up", "down"): (f"{side_name} Short Covering", "blue"),
        ("down", "down"): (f"{side_name} Long Unwinding", "orange"),
    }
    result = labels.get((price_direction, oi_direction))
    if result is None:
        return OptionPositioning("No Clear Positioning", price_direction, oi_direction, "muted")
    return OptionPositioning(result[0], price_direction, oi_direction, result[1])
