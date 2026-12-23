"""Regression coverage for final-candle/official-daily OI disagreement."""
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api.upstox_client import UpstoxError
from database.models import Base, DailyClosingOI, FuturesSnapshot
from services.closing_oi import closing_state, fetch_daily_closes, latest_publishable_day, refresh_daily_closes
from services.historical_oi import get_futures_daily_change_series
from services.market_session import IST
from services.snapshot_collector import MarketSnapshotCollector, _historical_close_oi

DAY = date(2026, 11, 2)
KEY = "NSE_FO|61701"


def candle(day, oi, clock="00:00:00", close=42.55):
    return [f"{day}T{clock}+05:30", 42, 43, 41, close, 29604000, oi]


class ClosingOITest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite://")
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine)
        self.client = SimpleNamespace(historical_candles=Mock(return_value=[
            candle(DAY, 104268000), candle(date(2026, 10, 30), 105156000),
        ]))

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def snapshot(self, oi=117204000, key=KEY):
        self.session.add(FuturesSnapshot(
            timestamp=datetime(2026, 11, 2, 15, 40, tzinfo=IST), symbol="SAGILITY",
            instrument_key=key, expiry=date(2026, 11, 23), lot_size=12000,
            spot_price=Decimal("42.74"), futures_ltp=Decimal("42.60"),
            futures_oi=oi, futures_daily_change_oi=-6984000,
        ))
        self.session.flush()

    def refresh(self):
        return refresh_daily_closes(self.session, self.client, KEY, date(2026, 10, 15), DAY)

    def test_daily_record_is_separate_from_intraday_and_delta_is_rebased(self):
        self.snapshot()
        self.assertEqual(self.refresh(), 2)
        point = get_futures_daily_change_series(self.session, "SAGILITY", DAY)[-1]
        self.assertEqual(point.futures_oi, 117204000)
        self.assertEqual(point.futures_daily_change_oi // 12000, 1004)
        self.assertEqual(point.previous_close_date, date(2026, 10, 30))
        state = closing_state(self.session, KEY, DAY, 12000)
        self.assertEqual(state["closing_oi_lots"], 8689)
        self.assertEqual(state["previous_close_oi_lots"], 8763)
        self.assertEqual(state["daily_change_oi_lots"], -74)
        self.assertEqual(state["source"], "UPSTOX_DAILY")

    def test_missing_daily_close_stays_pending_and_never_uses_final_candle(self):
        self.snapshot()
        state = closing_state(self.session, KEY, DAY, 12000)
        self.assertEqual(state["status"], "pending")
        self.assertIsNone(state["closing_oi"])
        self.assertIsNone(get_futures_daily_change_series(self.session, "SAGILITY", DAY)[-1].futures_daily_change_oi)

    def test_zero_oi_is_valid_and_source_revisions_replace_previous_value(self):
        self.refresh()
        self.client.historical_candles.return_value = [candle(DAY, 0)]
        self.refresh()
        self.assertEqual(self.session.get(DailyClosingOI, (KEY, DAY)).oi, 0)
        self.assertEqual(closing_state(self.session, KEY, DAY, 12000)["daily_change_oi_lots"], -8763)

    def test_rejects_minute_wrong_date_and_invalid_daily_oi(self):
        self.client.historical_candles.return_value = [
            candle(DAY, 117204000, "15:35:00"), candle(date(2026, 11, 3), 12),
            *[candle(DAY, x) for x in (None, -1, "nan", "Infinity", "1.5")],
            [], ["bad-date"],
        ]
        self.assertEqual(fetch_daily_closes(self.client, KEY, DAY, DAY), [])

    def test_latest_official_previous_session_across_weekend(self):
        previous = _historical_close_oi(self.client, KEY, DAY, 5)
        self.assertEqual(previous, 105156000)
        args = self.client.historical_candles.call_args.args
        self.assertEqual(args[-2:], ("days", 1))
        self.assertEqual(args[2], "2026-11-01")

    def test_contract_identity_prevents_rollover_baseline_reuse(self):
        self.refresh()
        self.assertIsNone(closing_state(self.session, "NSE_FO|OTHER_EXPIRY", DAY, 12000)["previous_close_oi"])

    def test_collector_retries_missing_source_and_ignores_prior_intraday_oi(self):
        collector = MarketSnapshotCollector(self.client, [])
        moment = datetime(2026, 11, 2, 10, 0, tzinfo=IST)
        self.client.historical_candles.return_value = []
        self.assertIsNone(collector._previous_futures_close_oi(self.session, KEY, moment))
        self.client.historical_candles.return_value = [candle(date(2026, 10, 30), 105156000)]
        self.assertEqual(collector._previous_futures_close_oi(self.session, KEY, moment), 105156000)
        self.assertEqual(self.client.historical_candles.call_count, 2)

    def test_publication_guard(self):
        self.assertEqual(latest_publishable_day(datetime(2026, 11, 2, 16, tzinfo=IST)), date(2026, 10, 30))
        self.assertEqual(latest_publishable_day(datetime(2026, 11, 2, 19, tzinfo=IST)), DAY)

    def test_expired_contract_uses_expiry_qualified_daily_endpoint(self):
        client = SimpleNamespace(_get=Mock(return_value={"candles": [candle(date(2026, 10, 20), 12000)]}))
        with patch('services.closing_oi.now_ist', return_value=datetime(2026, 11, 2, tzinfo=IST)):
            records = fetch_daily_closes(client, "NSE_FO|61700", date(2026, 10, 1), DAY, date(2026, 10, 27))
        self.assertEqual(records[0]["source"], "UPSTOX_EXPIRED_DAILY")
        self.assertEqual(records[0]["oi"], 12000)
        path = client._get.call_args.args[0]
        self.assertIn("NSE_FO%7C61700%7C27-10-2026/day/2026-10-27/2026-10-01", path)


if __name__ == "__main__":
    unittest.main()
