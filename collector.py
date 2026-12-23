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
from services.market_session import IST, MARKET_CLOSE, MARKET_OPEN, collection_schedule_slots, is_collection_session, now_ist
from services.snapshot_collector import MarketSnapshotCollector
from services.tracked_targets import load_tracked_targets
from sync_closing_oi import sync_all_closing_oi
from services.market_calendar import refresh_market_calendar


LOG = logging.getLogger("collector")


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(item for item in items if item))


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


def _additional_expiry_schedule(
    symbols: list[str], indexes: list[str], moment, interval_minutes: int,
) -> dict[tuple[str, str], tuple[int, ...]]:
    """Stagger expiry #2 every 30m and expiry #3 every 40m across targets."""
    local = moment.astimezone(IST)
    elapsed_minutes = max(0, local.hour * 60 + local.minute - (MARKET_OPEN.hour * 60 + MARKET_OPEN.minute))
    cycle_slot = elapsed_minutes // interval_minutes
    second_groups = max(1, (30 + interval_minutes - 1) // interval_minutes)
    third_groups = max(1, (40 + interval_minutes - 1) // interval_minutes)
    schedule = {}
    targets = [("stock", symbol) for symbol in symbols] + [("index", index) for index in indexes]
    for target_index, target in enumerate(targets):
        expiries = []
        if target_index % second_groups == cycle_slot % second_groups:
            expiries.append(1)
        if target_index % third_groups == cycle_slot % third_groups:
            expiries.append(2)
        schedule[target] = tuple(expiries)
    return schedule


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
    dynamic_symbols, dynamic_indexes = load_tracked_targets()
    symbols = _unique(symbols + dynamic_symbols)
    indexes = _unique(indexes + dynamic_indexes)
    moment = now_ist()
    total_targets = len(symbols) + len(indexes)
    try:
        refresh_market_calendar(collector.client)
    except UpstoxError:
        LOG.exception("Trading calendar unavailable; skipping collection rather than recording an unverified session.")
        return 0
    if not force and not is_collection_session(moment):
        LOG.info("Market closed at %s; no snapshot collected.", moment.strftime("%d %b %Y %I:%M:%S %p IST"))
        return total_targets
    try:
        prefetched_quotes = collector.prefetch_quotes(symbols, indexes)
    except Exception:
        LOG.exception("Batch spot/futures quote request failed; skipping this collection cycle.")
        return 0
    expiry_schedule = _additional_expiry_schedule(symbols, indexes, moment, collector.interval_minutes)
    LOG.info(
        "Additional expiry polls scheduled: expiry2=%d targets (30m), expiry3=%d targets (40m)",
        sum(1 in value for value in expiry_schedule.values()),
        sum(2 in value for value in expiry_schedule.values()),
    )
    successes = 0
    for symbol in symbols:
        try:
            result = collector.collect_symbol(
                symbol, moment, prefetched_quotes, expiry_schedule[("stock", symbol)]
            )
            LOG.info("Stored %s: timestamp=%s expiry=%s futures=%d options=%d", result.symbol, result.timestamp.isoformat(), result.expiry, result.futures_rows, result.option_rows)
            successes += 1
        except Exception:
            LOG.exception("Collection failed for %s", symbol)
    for index in indexes:
        try:
            result = collector.collect_index(
                index, moment, prefetched_quotes, expiry_schedule[("index", index)]
            )
            LOG.info("Stored %s: timestamp=%s expiry=%s futures=%d options=%d", result.symbol, result.timestamp.isoformat(), result.expiry, result.futures_rows, result.option_rows)
            successes += 1
        except Exception:
            LOG.exception("Collection failed for %s", index)
    return successes


def run_startup_backfill(backfill: BackfillService, symbols: list[str], indexes: list[str]) -> None:
    moment = now_ist()
    if not is_collection_session(moment):
        LOG.info("Startup backfill skipped: outside the market collection session.")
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
        dynamic_symbols, dynamic_indexes = load_tracked_targets()
        symbols = _unique(symbols + dynamic_symbols)
        indexes = _unique(indexes + dynamic_indexes)
        create_schema()
        client = UpstoxClient(token)
        refresh_market_calendar(client)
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
        # Retry after publication and before the next session. Each run also
        # revisits recent records so broker corrections are picked up.
        scheduler.add_job(sync_all_closing_oi, "cron", day_of_week="*", hour="8,18,21",
                          minute=45, args=[client], max_instances=1, coalesce=True)
        for hour, minutes in collection_schedule_slots(interval).items():
            scheduler.add_job(
                run_cycle, "cron", day_of_week="*", hour=hour,
                minute=",".join(str(minute) for minute in minutes),
                args=[collector, symbols, indexes], max_instances=1, coalesce=True,
            )
        LOG.info(
            "Collector started: stocks=%d indexes=%d interval=%dm market_hours=%s-%s IST",
            len(symbols), len(indexes), interval,
            MARKET_OPEN.strftime("%H:%M"), MARKET_CLOSE.strftime("%H:%M"),
        )
        scheduler.start()
    except (ValueError, DatabaseConfigurationError, UpstoxError) as exc:
        LOG.error("%s", exc)
        return 2
    except KeyboardInterrupt:
        LOG.info("Collector stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
