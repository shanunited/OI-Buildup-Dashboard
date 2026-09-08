from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo


def indian_number(value: float | int | None) -> str:
    if value is None:
        return "N/A"
    sign = "-" if value < 0 else ""
    digits = str(int(round(abs(value))))
    if len(digits) <= 3:
        return sign + digits
    tail, head = digits[-3:], digits[:-3]
    groups = []
    while head:
        groups.append(head[-2:])
        head = head[:-2]
    return sign + ",".join(reversed(groups)) + "," + tail


def decimal(value: float | None, places: int = 2) -> str:
    return "N/A" if value is None else f"{value:,.{places}f}"


def updated_at() -> str:
    return datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y, %I:%M:%S %p IST")
