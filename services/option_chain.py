from __future__ import annotations

from datetime import date
from typing import Any


def available_expiries(contracts: list[dict[str, Any]]) -> list[str]:
    today = date.today().isoformat()
    return sorted(
        {
            str(item["expiry"])
            for item in contracts
            if item.get("expiry") and str(item["expiry"]) >= today
        }
    )
