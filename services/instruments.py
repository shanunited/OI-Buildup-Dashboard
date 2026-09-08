from __future__ import annotations

import gzip
import json
from datetime import date, datetime
from typing import Any

import requests

from api.upstox_client import UpstoxError


NSE_INSTRUMENTS_URL = (
    "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
)
BSE_INSTRUMENTS_URL = (
    "https://assets.upstox.com/market-quote/instruments/exchange/BSE.json.gz"
)
INDEX_INSTRUMENTS = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANK NIFTY": "NSE_INDEX|Nifty Bank",
    "SENSEX": "BSE_INDEX|SENSEX",
}
INDEX_UNDERLYING_SYMBOLS = {
    "NIFTY 50": "NIFTY",
    "BANK NIFTY": "BANKNIFTY",
    "SENSEX": "SENSEX",
}


def download_nse_instruments(timeout: int = 30) -> list[dict[str, Any]]:
    return download_exchange_instruments(NSE_INSTRUMENTS_URL, "NSE", timeout)


def download_bse_instruments(timeout: int = 30) -> list[dict[str, Any]]:
    return download_exchange_instruments(BSE_INSTRUMENTS_URL, "BSE", timeout)


def download_derivative_instruments(timeout: int = 30) -> list[dict[str, Any]]:
    return download_nse_instruments(timeout) + download_bse_instruments(timeout)


def download_exchange_instruments(url: str, exchange: str, timeout: int = 30) -> list[dict[str, Any]]:
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        data = json.loads(gzip.decompress(response.content))
    except (requests.RequestException, OSError, json.JSONDecodeError) as exc:
        raise UpstoxError(f"Could not load the Upstox {exchange} instrument master: {exc}") from exc
    if not isinstance(data, list):
        raise UpstoxError(f"The Upstox {exchange} instrument master was malformed.")
    return data


def fno_stocks(instruments: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Return unique NSE equity underlyings that currently have option contracts."""
    stocks: dict[str, dict[str, str]] = {}
    for item in instruments:
        if (
            item.get("segment") != "NSE_FO"
            or item.get("instrument_type") not in {"CE", "PE"}
            or item.get("underlying_type") != "EQUITY"
            or not item.get("underlying_key")
        ):
            continue
        symbol = str(item.get("underlying_symbol") or "").strip()
        if symbol:
            stocks[symbol] = {
                "symbol": symbol,
                "name": str(item.get("name") or symbol),
                "instrument_key": str(item["underlying_key"]),
                "exchange": str(item.get("exchange") or "NSE"),
            }
    return sorted(stocks.values(), key=lambda item: item["symbol"])


def stock_label(stock: dict[str, str]) -> str:
    return f"{stock['symbol']} — {stock['name']}"


def parse_instrument_expiry(value: Any) -> date | None:
    if value is None:
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000).date()
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError, OSError):
        return None


def resolve_stock(instruments: list[dict[str, Any]], symbol: str) -> dict[str, str]:
    wanted = symbol.strip().upper()
    stock = next((item for item in fno_stocks(instruments) if item["symbol"].upper() == wanted), None)
    if stock is None:
        raise UpstoxError(f"{wanted} is not a current NSE F&O stock.")
    return stock


def nearest_stock_future(instruments: list[dict[str, Any]], symbol: str) -> dict[str, Any]:
    return nearest_future(instruments, symbol, "EQUITY")


def resolve_index(display_name: str) -> dict[str, str]:
    name = display_name.strip().upper()
    matched = next((item for item in INDEX_INSTRUMENTS if item.upper() == name), None)
    if matched is None:
        matched = next(
            (
                item
                for item, underlying_symbol in INDEX_UNDERLYING_SYMBOLS.items()
                if underlying_symbol.upper() == name
            ),
            None,
        )
    if matched is None:
        raise UpstoxError(f"{display_name} is not a configured index.")
    exchange = str(INDEX_INSTRUMENTS[matched]).split("_", 1)[0]
    return {
        "symbol": matched,
        "name": matched,
        "instrument_key": INDEX_INSTRUMENTS[matched],
        "exchange": exchange,
    }


def nearest_index_future(instruments: list[dict[str, Any]], display_name: str) -> dict[str, Any]:
    index = resolve_index(display_name)
    underlying_symbol = INDEX_UNDERLYING_SYMBOLS[index["symbol"]]
    return nearest_future(instruments, underlying_symbol, "INDEX")


def nearest_future(instruments: list[dict[str, Any]], underlying_symbol: str, underlying_type: str) -> dict[str, Any]:
    today = date.today()
    candidates = []
    for item in instruments:
        expiry = parse_instrument_expiry(item.get("expiry"))
        if (
            str(item.get("segment", "")).endswith("_FO")
            and item.get("instrument_type") == "FUT"
            and str(item.get("underlying_type", "")).upper() == underlying_type
            and str(item.get("underlying_symbol", "")).upper() == underlying_symbol.upper()
            and expiry
            and expiry >= today
        ):
            candidates.append((expiry, item))
    if not candidates:
        raise UpstoxError(f"No current futures contract was found for {underlying_symbol}.")
    expiry, future = min(candidates, key=lambda pair: pair[0])
    return {**future, "parsed_expiry": expiry}
