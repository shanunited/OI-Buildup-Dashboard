"""Phase 1 Upstox NIFTY option-chain connectivity and OI test.

This script only reads market data. It does not place or modify orders.
"""

from __future__ import annotations

import os
import sys
from datetime import date
from typing import Any

import pandas as pd
import requests
from dotenv import load_dotenv


BASE_URL = "https://api.upstox.com"
NIFTY_KEY = "NSE_INDEX|Nifty 50"
STRIKES_EACH_SIDE = 10
TIMEOUT_SECONDS = 20


class UpstoxError(RuntimeError):
    """A concise, user-facing Upstox API error."""


class UpstoxClient:
    def __init__(self, access_token: str) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/json",
                "Authorization": f"Bearer {access_token}",
            }
        )

    def get(self, path: str, params: dict[str, str]) -> Any:
        try:
            response = self.session.get(
                f"{BASE_URL}{path}", params=params, timeout=TIMEOUT_SECONDS
            )
        except requests.Timeout as exc:
            raise UpstoxError("Upstox request timed out. Try again shortly.") from exc
        except requests.RequestException as exc:
            raise UpstoxError(f"Network error while contacting Upstox: {exc}") from exc

        if response.status_code == 401:
            raise UpstoxError(
                "Authentication failed (HTTP 401). Generate a fresh Upstox access "
                "token and update UPSTOX_ACCESS_TOKEN in .env."
            )
        if response.status_code == 429:
            raise UpstoxError("Upstox rate limit reached (HTTP 429). Wait and retry.")

        try:
            payload = response.json()
        except ValueError as exc:
            raise UpstoxError(
                f"Upstox returned non-JSON data (HTTP {response.status_code})."
            ) from exc

        if not response.ok or payload.get("status") != "success":
            errors = payload.get("errors") or payload.get("message") or payload
            raise UpstoxError(
                f"Upstox API error (HTTP {response.status_code}): {errors}"
            )
        return payload.get("data")

    def option_contracts(self, underlying_key: str) -> list[dict[str, Any]]:
        data = self.get(
            "/v2/option/contract", {"instrument_key": underlying_key}
        )
        if not isinstance(data, list) or not data:
            raise UpstoxError("No NIFTY option contracts were returned by Upstox.")
        return data

    def option_chain(
        self, underlying_key: str, expiry_date: str
    ) -> list[dict[str, Any]]:
        data = self.get(
            "/v2/option/chain",
            {"instrument_key": underlying_key, "expiry_date": expiry_date},
        )
        if not isinstance(data, list) or not data:
            raise UpstoxError(f"No option-chain data was returned for {expiry_date}.")
        return data

    def ltp(self, instrument_key: str) -> float:
        data = self.get(
            "/v3/market-quote/ltp", {"instrument_key": instrument_key}
        )
        if not isinstance(data, dict) or not data:
            raise UpstoxError("No NIFTY LTP data was returned by Upstox.")

        quote = next(
            (
                value
                for value in data.values()
                if isinstance(value, dict)
                and value.get("instrument_token") == instrument_key
            ),
            next(iter(data.values())),
        )
        try:
            return float(quote["last_price"])
        except (KeyError, TypeError, ValueError) as exc:
            raise UpstoxError("The NIFTY LTP response was malformed.") from exc


def nearest_expiry(contracts: list[dict[str, Any]]) -> str:
    today = date.today().isoformat()
    expiries = sorted(
        {
            str(contract["expiry"])
            for contract in contracts
            if contract.get("expiry") and str(contract["expiry"]) >= today
        }
    )
    if not expiries:
        raise UpstoxError("Upstox returned no current or future NIFTY expiries.")
    return expiries[0]


def market_value(option: Any, field: str) -> float | None:
    if not isinstance(option, dict):
        return None
    market_data = option.get("market_data")
    if not isinstance(market_data, dict) or market_data.get(field) is None:
        return None
    try:
        return float(market_data[field])
    except (TypeError, ValueError):
        return None


def change_oi(option: Any) -> float | None:
    """Current OI minus previous OI, using official option-chain fields."""
    oi = market_value(option, "oi")
    prev_oi = market_value(option, "prev_oi")
    return None if oi is None or prev_oi is None else oi - prev_oi


def chain_dataframe(chain: list[dict[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, float | None]] = []
    for item in chain:
        try:
            strike = float(item["strike_price"])
        except (KeyError, TypeError, ValueError):
            continue
        call = item.get("call_options")
        put = item.get("put_options")
        rows.append(
            {
                "strike_price": strike,
                "call_oi": market_value(call, "oi"),
                "call_change_oi": change_oi(call),
                "put_oi": market_value(put, "oi"),
                "put_change_oi": change_oi(put),
            }
        )

    frame = pd.DataFrame(
        rows,
        columns=[
            "strike_price",
            "call_oi",
            "call_change_oi",
            "put_oi",
            "put_change_oi",
        ],
    )
    if frame.empty:
        raise UpstoxError("The option-chain response contained no valid strikes.")
    return frame.sort_values("strike_price").drop_duplicates("strike_price")


def around_atm(
    frame: pd.DataFrame, spot: float, each_side: int = STRIKES_EACH_SIDE
) -> tuple[pd.DataFrame, float]:
    ordered = frame.sort_values("strike_price").reset_index(drop=True)
    atm_index = (ordered["strike_price"] - spot).abs().idxmin()
    start = max(0, atm_index - each_side)
    stop = min(len(ordered), atm_index + each_side + 1)
    return ordered.iloc[start:stop].copy(), float(ordered.loc[atm_index, "strike_price"])


def main() -> int:
    load_dotenv()
    token = os.getenv("UPSTOX_ACCESS_TOKEN", "").strip()
    if not token:
        print(
            "ERROR: UPSTOX_ACCESS_TOKEN is missing. Copy .env.example to .env, "
            "then paste your access token into .env.",
            file=sys.stderr,
        )
        return 2

    try:
        client = UpstoxClient(token)
        contracts = client.option_contracts(NIFTY_KEY)
        expiry = nearest_expiry(contracts)
        spot = client.ltp(NIFTY_KEY)
        chain = client.option_chain(NIFTY_KEY, expiry)
        frame = chain_dataframe(chain)
        displayed, atm = around_atm(frame, spot)
    except UpstoxError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    printable = displayed.copy()
    for column in printable.columns:
        printable[column] = printable[column].map(
            lambda value: "NA" if pd.isna(value) else f"{value:,.0f}"
        )

    print("Authentication: successful")
    print(f"Instrument: NIFTY 50 ({NIFTY_KEY})")
    print(f"Nearest expiry: {expiry}")
    print(f"Spot/LTP: {spot:,.2f}")
    print(f"Nearest ATM strike: {atm:,.0f}")
    print("\nOI snapshot (about 10 strikes below and above ATM):")
    print(printable.to_string(index=False))
    print(
        "\nChange OI is current oi minus prev_oi from the official option-chain "
        "response; it is not derived from price."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
