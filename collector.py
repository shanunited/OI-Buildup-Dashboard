"""Independent Upstox-to-PostgreSQL market snapshot collector."""

from __future__ import annotations

import argparse
import logging
import os

from apscheduler.schedulers.blocking import BlockingScheduler
from dotenv import load_dotenv

from api.upstox_client import UpstoxClient, UpstoxError
from database.connection import DatabaseConfigurationError, create_schema
from services.backfill_service import BackfillService
from services.instruments import INDEX_INSTRUMENTS, download_derivative_instruments, fno_stocks
from services.market_session import IST, MARKET_OPEN, is_collection_session, now_ist
from services.snapshot_collector import MarketSnapshotCollector


LOG = logging.getLogger("collector")


def _parse_csv_setting(name: str, default: str = "") -> list[str]:
    return [item.strip().upper() for item in os.getenv(name, default).split(",") if item.strip()]


def _expand_stock_symbols(raw_symbols: list[str], instruments: list[dict]) -> list[str]:
    if any(item == "ALL" for item in raw_symbols):
        return [stock["symbol"] for stock in fno_stocks(instruments)]
    return raw_symbols


def _expand_index_symbols(raw_indexes: list[str]) -> list[str]:
    if any(item == "ALL" for item in raw_indexes):
        return list(INDEX_INSTRUMENTS)
    configured = {name.upper(): name for name in INDEX_INSTRUMENTS}
    indexes: list[str] = []
    for item in raw_indexes:
        indexes.append(configured.get(item, item))
    return indexes


def settings(instruments: list[dict]) -> tuple[str, list[str], list[str], int]:
    load_dotenv()
    token = os.getenv("UPSTOX_ACCESS_TOKEN", "").strip()
    symbols = _expand_stock_symbols(_parse_csv_setting("TRACKED_SYMBOLS", "ALKEM"), instruments)
    indexes = _expand_index_symbols(_parse_csv_setting("TRACKED_INDEXES"))
    try:
        interval = int(os.getenv("COLLECTOR_INTERVAL_MINUTES", "5"))
    except ValueError as exc:
        raise ValueError("COLLECTOR_INTERVAL_MINUTES must be an integer.") from exc
    if not token:
        raise ValueError("UPSTOX_ACCESS_TOKEN is missing.")
    if not symbols and not indexes:
        raise ValueError("TRACKED_SYMBOLS or TRACKED_INDEXES must contain at least one instrument.")
    if interval < 1:
        raise ValueError("COLLECTOR_INTERVAL_MINUTES must be at least 1.")
    return token, symbols, indexes, interval


def run_cycle(collector: MarketSnapshotCollector, symbols: list[str], indexes: list[str], force: bool = False) -> int:
    moment = now_ist()
    total_targets = len(symbols) + len(indexes)
    if not force and not is_collection_session(moment):
        LOG.info("Market closed at %s; no snapshot collected.", moment.strftime("%d %b %Y %I:%M:%S %p IST"))
        return total_targets
    successes = 0
    for symbol in symbols:
        try:
            result = collector.collect_symbol(symbol, moment)
            LOG.info("Stored %s: timestamp=%s expiry=%s futures=%d options=%d", result.symbol, result.timestamp.isoformat(), result.expiry, result.futures_rows, result.option_rows)
            successes += 1
        except Exception:
            LOG.exception("Collection failed for %s", symbol)
    for index in indexes:
        try:
            result = collector.collect_index(index, moment)
            LOG.info("Stored %s: timestamp=%s expiry=%s futures=%d options=%d", result.symbol, result.timestamp.isoformat(), result.expiry, result.futures_rows, result.option_rows)
            successes += 1
        except Exception:
            LOG.exception("Collection failed for %s", index)
    return successes


def run_startup_backfill(backfill: BackfillService, symbols: list[str], indexes: list[str]) -> None:
    moment = now_ist()
    if moment.weekday() >= 5 or moment.time().replace(tzinfo=None) < MARKET_OPEN:
        LOG.info("Startup backfill skipped: outside current trading session preconditions.")
        return
    LOG.info("Startup backfill started: stocks=%d indexes=%d date=%s", len(symbols), len(indexes), moment.date().isoformat())
    for symbol in symbols:
        try:
            result = backfill.backfill_symbol(symbol, moment)
            if result.missing_times:
                LOG.info("Backfill complete for %s: missing=%d futures=%d options=%d", result.symbol, result.missing_times, result.futures_rows, result.option_rows)
        except Exception as exc:
            LOG.exception("Backfill failed for %s. Reason: %s. Continuing.", symbol, exc)
    for index in indexes:
        try:
            result = backfill.backfill_index(index, moment)
            if result.missing_times:
                LOG.info("Backfill complete for %s: missing=%d futures=%d options=%d", result.symbol, result.missing_times, result.futures_rows, result.option_rows)
        except Exception as exc:
            LOG.exception("Backfill failed for %s. Reason: %s. Continuing.", index, exc)


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect Upstox futures/options snapshots into PostgreSQL.")
    parser.add_argument("--once", action="store_true", help="Run one cycle and exit.")
    parser.add_argument("--force", action="store_true", help="Collect outside normal NSE session (testing only).")
    parser.add_argument("--backfill-only", action="store_true", help="Run startup backfill and exit.")
    parser.add_argument("--no-backfill", action="store_true", help="Skip automatic startup backfill.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    try:
        instruments = download_derivative_instruments()
        token, symbols, indexes, interval = settings(instruments)
        create_schema()
        client = UpstoxClient(token)
        collector = MarketSnapshotCollector(client, instruments, interval)
        backfill = BackfillService(client, instruments, interval)
        if args.backfill_only:
            run_startup_backfill(backfill, symbols, indexes)
            return 0
        if args.once:
            return 0 if run_cycle(collector, symbols, indexes, args.force) == len(symbols) + len(indexes) else 1
        if not args.no_backfill:
            run_startup_backfill(backfill, symbols, indexes)
        scheduler = BlockingScheduler(timezone=IST)
        scheduler.add_job(run_cycle, "interval", minutes=interval, args=[collector, symbols, indexes], max_instances=1, coalesce=True, next_run_time=now_ist())
        LOG.info("Collector started: stocks=%d indexes=%d interval=%dm", len(symbols), len(indexes), interval)
        scheduler.start()
    except (ValueError, DatabaseConfigurationError, UpstoxError) as exc:
        LOG.error("%s", exc)
        return 2
    except KeyboardInterrupt:
        LOG.info("Collector stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
