from __future__ import annotations

from urllib.parse import quote
from typing import Any

import requests


BASE_URL = "https://api.upstox.com"


class UpstoxError(RuntimeError):
    """Safe message suitable for display in Streamlit."""


class UpstoxClient:
    def __init__(self, access_token: str, timeout: int = 20) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {"Accept": "application/json", "Authorization": f"Bearer {access_token}"}
        )

    def _get(self, path: str, params: dict[str, str]) -> Any:
        try:
            response = self.session.get(
                f"{BASE_URL}{path}", params=params, timeout=self.timeout
            )
        except requests.Timeout as exc:
            raise UpstoxError("Upstox timed out. Please retry.") from exc
        except requests.RequestException as exc:
            raise UpstoxError(f"Could not reach Upstox: {exc}") from exc

        if response.status_code in (401, 403):
            raise UpstoxError(
                "Upstox authentication failed. Generate a fresh access token and "
                "update UPSTOX_ACCESS_TOKEN in .env."
            )
        if response.status_code == 429:
            raise UpstoxError("Upstox rate limit reached. Wait briefly, then refresh.")

        try:
            payload = response.json()
        except ValueError as exc:
            raise UpstoxError(
                f"Upstox returned malformed data (HTTP {response.status_code})."
            ) from exc
        if not response.ok or payload.get("status") != "success":
            detail = payload.get("errors") or payload.get("message") or "Unknown error"
            raise UpstoxError(f"Upstox rejected the request: {detail}")
        return payload.get("data")

    def option_contracts(self, underlying_key: str) -> list[dict[str, Any]]:
        data = self._get(
            "/v2/option/contract", {"instrument_key": underlying_key}
        )
        if not isinstance(data, list) or not data:
            raise UpstoxError("No option contracts are available for this instrument.")
        return data

    def option_chain(
        self, underlying_key: str, expiry_date: str
    ) -> list[dict[str, Any]]:
        data = self._get(
            "/v2/option/chain",
            {"instrument_key": underlying_key, "expiry_date": expiry_date},
        )
        if not isinstance(data, list) or not data:
            raise UpstoxError(
                "No live option-chain data is available for the selected expiry. "
                "The market may be closed or the contract may be unavailable."
            )
        return data

    def ltp(self, instrument_key: str) -> float:
        data = self._get(
            "/v3/market-quote/ltp", {"instrument_key": instrument_key}
        )
        if not isinstance(data, dict) or not data:
            raise UpstoxError("No spot/LTP quote is available for this instrument.")
        quote = next(
            (
                item
                for item in data.values()
                if isinstance(item, dict)
                and item.get("instrument_token") == instrument_key
            ),
            next(iter(data.values())),
        )
        try:
            return float(quote["last_price"])
        except (KeyError, TypeError, ValueError) as exc:
            raise UpstoxError("The spot/LTP response was malformed.") from exc

    def full_quotes(self, instrument_keys: list[str]) -> dict[str, dict[str, Any]]:
        """Return documented full quotes (LTP, OI and volume), up to 500 keys."""
        if not instrument_keys:
            return {}
        if len(instrument_keys) > 500:
            raise UpstoxError("A full-quote request cannot exceed 500 instruments.")
        data = self._get(
            "/v2/market-quote/quotes",
            {"instrument_key": ",".join(instrument_keys)},
        )
        if not isinstance(data, dict):
            raise UpstoxError("The Upstox full-market-quote response was malformed.")
        quotes: dict[str, dict[str, Any]] = {}
        for quote in data.values():
            if isinstance(quote, dict) and quote.get("instrument_token"):
                quotes[str(quote["instrument_token"])] = quote
        return quotes

    def intraday_candles(self, instrument_key: str, unit: str = "minutes", interval: int = 5) -> list[list[Any]]:
        data = self._get(
            f"/v3/historical-candle/intraday/{quote(instrument_key, safe='')}/{unit}/{interval}",
            {},
        )
        candles = data.get("candles") if isinstance(data, dict) else None
        if not isinstance(candles, list):
            raise UpstoxError("The Upstox intraday candle response was malformed.")
        return candles

    def historical_candles(
        self,
        instrument_key: str,
        from_date: str,
        to_date: str,
        unit: str = "minutes",
        interval: int = 5,
    ) -> list[list[Any]]:
        data = self._get(
            f"/v3/historical-candle/{quote(instrument_key, safe='')}/{unit}/{interval}/{to_date}/{from_date}",
            {},
        )
        candles = data.get("candles") if isinstance(data, dict) else None
        if not isinstance(candles, list):
            raise UpstoxError("The Upstox historical candle response was malformed.")
        return candles
