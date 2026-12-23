"""Convert provider OI quantities to exact whole lots at the API boundary."""

from dataclasses import asdict, is_dataclass
from decimal import Decimal, InvalidOperation


OI_FIELDS = (
    "futures_oi", "futures_daily_change_oi", "oi", "daily_change_oi",
    "current_oi", "previous_oi", "baseline_oi", "delta_oi", "oi_change", "previous_close_oi",
)


def valid_lot_size(value) -> int | None:
    try:
        number = Decimal(str(value))
        return int(number) if number.is_finite() and number > 0 and number == number.to_integral_value() else None
    except (InvalidOperation, TypeError, ValueError, OverflowError):
        return None


def to_lots(quantity, lot_size) -> int | None:
    size = valid_lot_size(lot_size)
    if quantity is None or size is None:
        return None
    try:
        value = Decimal(str(quantity))
        if not value.is_finite() or value % size:
            return None
        return int(value / size)
    except (InvalidOperation, TypeError, ValueError, OverflowError):
        return None


def with_oi_lots(point) -> dict:
    output = asdict(point) if is_dataclass(point) else dict(point)
    issues = []
    for field in OI_FIELDS:
        if field in output:
            output[field + "_lots"] = to_lots(output[field], output.get("lot_size"))
            if output[field] is not None and output[field + "_lots"] is None:
                issues.append(field)
    output["oi_lot_issues"] = issues
    return output
