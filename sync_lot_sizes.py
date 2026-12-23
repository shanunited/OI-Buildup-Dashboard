"""Fill missing lot sizes using exact, still-listed derivative contracts.

Run after schema migration. Raw OI values are never changed. Expired contracts
absent from the current master remain unknown rather than using a stock default.
"""

from __future__ import annotations

import argparse
import json
import os
from decimal import Decimal

from sqlalchemy import text

from api.upstox_client import UpstoxClient, UpstoxError
from database.connection import create_schema, get_engine
from services.instruments import INDEX_UNDERLYING_SYMBOLS, download_derivative_instruments, parse_instrument_expiry
from services.oi_units import valid_lot_size
from services.market_session import now_ist


def expired_option_metadata(client, groups) -> list[dict]:
    output = []
    for symbol, underlying_key, expiry in groups:
        try:
            records = client._get("/v2/expired-instruments/option/contract", {
                "instrument_key": underlying_key, "expiry_date": expiry.isoformat(),
            })
        except UpstoxError as exc:
            print(json.dumps({"expired_metadata_unavailable": symbol, "expiry": str(expiry), "detail": str(exc)}), flush=True)
            continue
        for record in records or []:
            if parse_instrument_expiry(record.get("expiry")) != expiry or record.get("underlying_key") != underlying_key:
                continue
            item = dict(record)
            parts = str(item.get("instrument_key") or "").split("|")
            if len(parts) == 3 and parts[2] == expiry.strftime("%d-%m-%Y"):
                item["instrument_key"] = "|".join(parts[:2])
            item.setdefault("underlying_symbol", symbol)
            output.append(item)
    return output


def metadata_rows(instruments: list[dict], wanted: set[str]) -> list[dict]:
    indexes = {value: key for key, value in INDEX_UNDERLYING_SYMBOLS.items()}
    rows = {}
    for item in instruments:
        key = str(item.get("instrument_key") or "")
        kind = str(item.get("instrument_type") or "")
        expiry = parse_instrument_expiry(item.get("expiry"))
        size = valid_lot_size(item.get("lot_size"))
        if key not in wanted or kind not in {"FUT", "CE", "PE"} or not expiry or not size:
            continue
        symbol = str(item.get("underlying_symbol") or "")
        if str(item.get("underlying_type") or "").upper() == "INDEX":
            symbol = indexes.get(symbol, symbol)
        rows[(key, expiry)] = {
            "instrument_key": key, "expiry": expiry, "symbol": symbol,
            "kind": kind, "underlying_key": str(item.get("underlying_key") or ""),
            "strike_price": Decimal(str(item.get("strike_price") or 0)), "lot_size": size,
        }
    return list(rows.values())


def sync_lot_sizes(instruments: list[dict], *, dry_run: bool = False, symbol: str | None = None, engine=None) -> dict:
    engine = engine or get_engine()
    with engine.begin() as connection:
        connection.execute(text("SET LOCAL lock_timeout = '10s'"))
        connection.execute(text("SET LOCAL statement_timeout = '180s'"))
        wanted = set(connection.scalars(text(
            "SELECT instrument_key FROM futures_snapshots WHERE lot_size IS NULL AND (:symbol IS NULL OR symbol = :symbol) GROUP BY instrument_key "
            "UNION SELECT option_instrument_key FROM option_snapshots WHERE lot_size IS NULL AND (:symbol IS NULL OR symbol = :symbol) GROUP BY option_instrument_key"
        ), {"symbol": symbol}))
        rows = metadata_rows(instruments, wanted)
        # A trading symbol may change while the underlying ISIN/key stays the same.
        # Preserve stored symbols and accept a rename only with that stable identity.
        aliases = {}
        for stored_symbol, underlying_key in connection.execute(text(
            "SELECT DISTINCT symbol, underlying_instrument_key FROM option_snapshots "
            "WHERE (:symbol IS NULL OR symbol = :symbol)"
        ), {"symbol": symbol}):
            aliases.setdefault(underlying_key, set()).add(stored_symbol)
        expanded = []
        for row in rows:
            for stored_symbol in aliases.get(row["underlying_key"], set()) | {row["symbol"]}:
                expanded.append({**row, "symbol": stored_symbol})
        rows = expanded
        if not rows:
            return {"matched_contracts": 0, "updated_futures": 0, "updated_options": 0}
        connection.execute(text("""
            CREATE TEMP TABLE oi_lot_metadata (
                instrument_key TEXT, expiry DATE, symbol VARCHAR(50), kind VARCHAR(4),
                underlying_key TEXT, strike_price NUMERIC(18,4), lot_size INTEGER,
                PRIMARY KEY (instrument_key, expiry, symbol)
            ) ON COMMIT DROP
        """))
        connection.execute(text("""
            INSERT INTO oi_lot_metadata VALUES
            (:instrument_key, :expiry, :symbol, :kind, :underlying_key, :strike_price, :lot_size)
        """), rows)
        connection.execute(text("ANALYZE oi_lot_metadata"))
        future_match = """s.lot_size IS NULL AND m.kind = 'FUT'
            AND s.instrument_key = m.instrument_key AND s.expiry = m.expiry AND s.symbol = m.symbol"""
        option_match = """s.lot_size IS NULL AND s.option_type = m.kind
            AND s.option_instrument_key = m.instrument_key AND s.expiry = m.expiry AND s.symbol = m.symbol
            AND s.underlying_instrument_key = m.underlying_key AND s.strike_price = m.strike_price"""
        counts = {"matched_contracts": len({(row["instrument_key"], row["expiry"]) for row in rows})}
        for name, table, match in (("futures", "futures_snapshots", future_match), ("options", "option_snapshots", option_match)):
            match += " AND (:symbol IS NULL OR s.symbol = :symbol)"
            if dry_run:
                count = connection.scalar(text(f"SELECT count(*) FROM {table} s JOIN oi_lot_metadata m ON {match}"), {"symbol": symbol})
            else:
                count = connection.execute(text(f"UPDATE {table} s SET lot_size = m.lot_size FROM oi_lot_metadata m WHERE {match}"), {"symbol": symbol}).rowcount
            counts["eligible_" + name if dry_run else "updated_" + name] = count
            counts["missing_" + name] = connection.scalar(text(f"SELECT count(*) FROM {table} WHERE lot_size IS NULL AND (:symbol IS NULL OR symbol = :symbol)"), {"symbol": symbol})
        if not dry_run:
            connection.execute(text("""
                UPDATE instruments i SET lot_size = m.lot_size FROM oi_lot_metadata m
                WHERE i.lot_size IS NULL AND i.instrument_key = m.instrument_key
                    AND i.symbol = m.symbol AND i.instrument_type = m.kind
            """))
        return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--symbol", help="Sync one stored symbol only")
    parser.add_argument("--include-expired", action="store_true", help="Also query expired-option metadata using the configured Upstox access")
    args = parser.parse_args()
    instruments = download_derivative_instruments()
    create_schema()
    if args.include_expired:
        with get_engine().connect() as connection:
            groups = list(connection.execute(text(
                "SELECT DISTINCT symbol, underlying_instrument_key, expiry FROM option_snapshots "
                "WHERE lot_size IS NULL AND expiry < :today AND (:symbol IS NULL OR symbol = :symbol)"
            ), {"today": now_ist().date(), "symbol": args.symbol}))
        token = os.getenv("UPSTOX_ACCESS_TOKEN", "").strip()
        if groups and token:
            instruments.extend(expired_option_metadata(UpstoxClient(token), groups))
    if args.dry_run or args.symbol:
        print(json.dumps(sync_lot_sizes(instruments, dry_run=args.dry_run, symbol=args.symbol)))
        return
    with get_engine().connect() as connection:
        symbols = list(connection.scalars(text(
            "SELECT symbol FROM futures_snapshots WHERE lot_size IS NULL GROUP BY symbol "
            "UNION SELECT symbol FROM option_snapshots WHERE lot_size IS NULL GROUP BY symbol ORDER BY symbol"
        )))
    totals = {"matched_contracts": 0, "updated_futures": 0, "updated_options": 0}
    for symbol in symbols:
        result = sync_lot_sizes(instruments, symbol=symbol)
        for key in totals:
            totals[key] += result.get(key, 0)
        print(json.dumps({"symbol": symbol, **result}), flush=True)
    with get_engine().connect() as connection:
        for name, table in (("futures", "futures_snapshots"), ("options", "option_snapshots")):
            totals["missing_" + name] = connection.scalar(text(f"SELECT count(*) FROM {table} WHERE lot_size IS NULL"))
    print(json.dumps({"total": totals}), flush=True)


if __name__ == "__main__":
    main()
