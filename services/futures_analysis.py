from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class FuturesBuildUp:
    classification: str
    price_direction: str | None
    oi_direction: str | None
    color: str
    sufficient_data: bool


def _direction(value: int | float | Decimal | None) -> str | None:
    if value is None:
        return None
    if value > 0:
        return "up"
    if value < 0:
        return "down"
    return "flat"


def classify_futures_build_up(
    price_change: int | float | Decimal | None,
    oi_change: int | float | Decimal | None,
) -> FuturesBuildUp:
    """Classify futures positioning without producing a trade recommendation."""
    price_direction = _direction(price_change)
    oi_direction = _direction(oi_change)
    if price_direction is None or oi_direction is None:
        return FuturesBuildUp("Insufficient historical data", price_direction, oi_direction, "muted", False)
    classifications = {
        ("up", "up"): ("Long Buildup", "green"),
        ("down", "up"): ("Short Buildup", "red"),
        ("up", "down"): ("Short Covering", "blue"),
        ("down", "down"): ("Long Unwinding", "orange"),
    }
    result = classifications.get((price_direction, oi_direction))
    if result is None:
        return FuturesBuildUp("No Clear Buildup", price_direction, oi_direction, "muted", True)
    return FuturesBuildUp(result[0], price_direction, oi_direction, result[1], True)
