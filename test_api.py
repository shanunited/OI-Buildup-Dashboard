"""Compare API responses with the data pipeline used by Streamlit."""

from __future__ import annotations

import hashlib
import json
import os
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api.server import app, get_db, get_upstox_client
from database.models import Base, DailyClosingOI, FuturesSnapshot, OptionSnapshot
from services.historical_oi import (
    get_futures_daily_change_series,
    get_futures_history,
    get_futures_rolling_series,
    get_option_rolling_series,
    get_options_daily_change_series,
)
from services.instruments import INDEX_INSTRUMENTS
from services.oi_analysis import select_around_atm, summary, to_dataframe


EXPIRY = date(2030, 1, 31)
DAY = date(2026, 8, 28)
SYMBOL = "NIFTY 50"
KEY = INDEX_INSTRUMENTS[SYMBOL]


class FakeUpstoxClient:
    def historical_candles(self, *args, **kwargs):
        return []

    def full_quotes(self, keys):
        return {"TEST_FUT": dict(instrument_token="TEST_FUT", symbol="TEST", oi=10000, previous_oi=9550,
                                  last_price=5312., volume=1000, timestamp="2026-08-28T10:30:00+05:30",
                                  ohlc={"ts": int(datetime(2026, 8, 28, tzinfo=ZoneInfo("Asia/Kolkata")).timestamp() * 1000)}),
                KEY: dict(instrument_token=KEY, last_price=5302.)}

    def _get(self, path, params):
        if path == "/v2/market/oi":
            return {"expiry": params["expiry"], "call_put_oi_data_list": []}
        raise AssertionError(path)

    def option_contracts(self, instrument_key: str) -> list[dict]:
        assert instrument_key == KEY
        return [
            {"expiry": EXPIRY.isoformat(), "weekly": True, "instrument_key": f"CHAIN_{side}_{strike}", "lot_size": size,
                "instrument_type": side, "strike_price": strike, "underlying_key": KEY, "underlying_symbol": SYMBOL}
            for strike in (5250, 5300, 5350) for side, size in (("CE", 50), ("PE", 100))
        ]

    def ltp(self, instrument_key: str) -> float:
        assert instrument_key == KEY
        return 5302.0

    def option_chain(self, instrument_key: str, expiry_date: str) -> list[dict]:
        assert instrument_key == KEY and expiry_date == EXPIRY.isoformat()
        return [
            {
                "strike_price": strike,
                "call_options": {"instrument_key": f"CHAIN_CE_{strike}", "market_data": {"oi": 1000 + offset * 50, "prev_oi": 900, "ltp": 50 - offset}},
                "put_options": {"instrument_key": f"CHAIN_PE_{strike}", "market_data": {"oi": 2000 + offset * 100, "prev_oi": 1800, "ltp": 40 + offset}},
            }
            for offset, strike in enumerate((5250, 5300, 5350))
        ]


class ApiParityTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = patch("api.server.now_ist", return_value=datetime(2026, 8, 28, 10, 30, tzinfo=ZoneInfo("Asia/Kolkata")))
        self.clock.start()
        self.calendar_refresh = patch("api.server.refresh_market_calendar")
        self.calendar_refresh.start()
        self.calendar_data = patch("services.market_calendar.calendar_data", return_value={})
        self.calendar_data.start()
        self.master = patch("api.server._derivative_instruments", return_value=[dict(
            instrument_key="TEST_FUT", trading_symbol="TEST", segment="NSE_FO", instrument_type="FUT",
            underlying_type="INDEX", underlying_symbol="NIFTY", lot_size=25, expiry=EXPIRY.isoformat())])
        self.master.start()
        salt = bytes.fromhex("0102030405060708090a0b0c0d0e0f10")
        self.env = patch.dict(os.environ, {
            "DASHBOARD_USERNAME": "viewer",
            "DASHBOARD_PASSWORD_SALT": salt.hex(),
            "DASHBOARD_PASSWORD_HASH": hashlib.pbkdf2_hmac("sha256", b"test-password", salt, 600_000).hex(),
        })
        self.env.start()
        self.engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine)
        self.session.add(DailyClosingOI(
            instrument_key="TEST_FUT", trading_date=DAY - timedelta(days=1), oi=9550,
            source="UPSTOX_DAILY", fetched_at=datetime.now(ZoneInfo("Asia/Kolkata")),
        ))
        start = datetime(2026, 8, 28, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        for index in range(2):
            moment = start + timedelta(minutes=5 * index)
            self.session.add(FuturesSnapshot(
                timestamp=moment, symbol=SYMBOL, instrument_key="TEST_FUT", expiry=EXPIRY, lot_size=25,
                spot_price=Decimal("5302"), futures_ltp=Decimal(5310 + index),
                futures_oi=10000 + index * 100, futures_daily_change_oi=500 + index * 50,
            ))
            for side in ("CE", "PE"):
                self.session.add(OptionSnapshot(
                    timestamp=moment, symbol=SYMBOL, underlying_instrument_key=KEY,
                    expiry=EXPIRY, strike_price=Decimal("5300"), option_type=side,
                    option_instrument_key=f"TEST_{side}", ltp=Decimal(40 + index),
                    lot_size=50 if side == "CE" else 100,
                    oi=2000 + index * 100, daily_change_oi=200 + index * (50 if side == "CE" else 100),
                ))
        self.session.commit()
        self.upstox = FakeUpstoxClient()
        app.dependency_overrides[get_upstox_client] = lambda: self.upstox
        app.dependency_overrides[get_db] = lambda: self.session
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.clock.stop()
        self.calendar_refresh.stop()
        self.calendar_data.stop()
        self.master.stop()
        self.client.close()
        app.dependency_overrides.clear()
        self.session.close()
        self.engine.dispose()
        self.env.stop()

    def get(self, path: str, **params):
        return self.client.get(path, params=params, auth=("viewer", "test-password"))

    def assert_raw_series(self, actual, expected) -> None:
        expected = jsonable_encoder(expected)
        self.assertEqual(len(actual), len(expected))
        self.assertEqual([{key: point[key] for key in original} for point, original in zip(actual, expected)], expected)

    def test_live_overview_matches_streamlit_pipeline(self) -> None:
        response = self.get("/api/market/overview", kind="index", symbol=SYMBOL, expiry=EXPIRY.isoformat(), strikes=3)
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        frame, atm = select_around_atm(to_dataframe(self.upstox.option_chain(KEY, EXPIRY.isoformat())), 5302.0, 1)
        expected_rows = frame.astype(object).where(frame.notna(), None).to_dict(orient="records")
        self.assert_raw_series(payload["rows"], expected_rows)
        self.assertEqual(payload["atm"], atm)
        self.assertEqual(payload["spot"], 5302.0)
        self.assertEqual(payload["expiry_kind"], "Weekly")
        self.assertEqual(payload["analytics"], jsonable_encoder(summary(frame)))

    def test_history_matches_streamlit_services(self) -> None:
        response = self.get(
            "/api/history", symbol=SYMBOL, expiry=EXPIRY.isoformat(),
            trading_date=DAY.isoformat(), sampling_minutes=5, strikes=5300,
        )
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        futures = get_futures_daily_change_series(self.session, SYMBOL, DAY, 5)
        futures_history = get_futures_history(self.session, SYMBOL, DAY, 5)
        futures_rolling = get_futures_rolling_series(self.session, SYMBOL, DAY, 5)
        options = get_options_daily_change_series(self.session, SYMBOL, DAY, EXPIRY, [5300], 5)
        options_rolling = {
            side: get_option_rolling_series(self.session, SYMBOL, DAY, EXPIRY, [5300], side, 5)
            for side in ("CE", "PE")
        }
        self.assert_raw_series(payload["futures"], futures)
        self.assert_raw_series(payload["futures_history"], futures_history)
        self.assert_raw_series(payload["futures_rolling"], futures_rolling)
        for side in ("CE", "PE"):
            self.assert_raw_series(payload["options"][side]["5300"], options[side][Decimal("5300")])
            self.assert_raw_series(payload["options_rolling"][side]["5300"], options_rolling[side][Decimal("5300")])

    def test_contract_specific_lots_and_raw_values(self) -> None:
        overview = self.get("/api/market/overview", kind="index", symbol=SYMBOL, expiry=EXPIRY.isoformat(), strikes=3).json()
        self.assertEqual(overview["rows"][1]["call_oi"], 1050)
        self.assertEqual(overview["rows"][1]["call_oi_lots"], 21)
        self.assertEqual(overview["rows"][1]["call_daily_change_oi_lots"], 3)
        self.assertEqual(overview["rows"][1]["put_oi_lots"], 21)
        self.assertEqual(overview["analytics_lots"]["call_oi"], 63)
        self.assertEqual(overview["analytics_lots"]["pcr_oi"], 1)
        payload = self.get("/api/history", symbol=SYMBOL, expiry=EXPIRY.isoformat(), trading_date=DAY.isoformat(), strikes=5300).json()
        self.assertEqual(payload["oi_display_unit"], "lots")
        self.assertEqual(payload["oi_conversion_issue_count"], 0)
        self.assertEqual(payload["futures"][-1]["futures_oi_lots"], 404)
        self.assertEqual(payload["futures"][-1]["futures_daily_change_oi_lots"], 22)
        self.assertEqual(payload["futures_rolling"][-1]["delta_oi_lots"], 4)
        self.assertEqual(payload["options"]["CE"]["5300"][-1]["oi_lots"], 42)
        self.assertEqual(payload["options"]["PE"]["5300"][-1]["oi_lots"], 21)

    def test_unverified_lots_are_missing_instead_of_rounded(self) -> None:
        option = self.session.query(OptionSnapshot).filter_by(option_type="CE").first()
        option.oi = 2001
        future = self.session.query(FuturesSnapshot).first()
        future.lot_size = None
        self.session.commit()
        payload = self.get("/api/history", symbol=SYMBOL, expiry=EXPIRY.isoformat(), trading_date=DAY.isoformat(), strikes=5300).json()
        self.assertIsNone(payload["futures"][0]["futures_oi_lots"])
        self.assertEqual(payload["options"]["CE"]["5300"][0]["oi"], 2001)
        self.assertIsNone(payload["options"]["CE"]["5300"][0]["oi_lots"])
        self.assertGreater(payload["oi_conversion_issue_count"], 0)

    def test_official_close_is_independent_of_intraday_sampling(self) -> None:
        self.session.add(DailyClosingOI(
            instrument_key="TEST_FUT", trading_date=DAY, oi=9000,
            source="UPSTOX_DAILY", fetched_at=datetime.now(ZoneInfo("Asia/Kolkata")),
        ))
        self.session.commit()
        for minutes in (5, 15, 30):
            payload = self.get("/api/history", symbol=SYMBOL, expiry=EXPIRY.isoformat(),
                               trading_date=DAY.isoformat(), sampling_minutes=minutes).json()
            closing = payload["futures_closing"]
            self.assertEqual(closing["closing_oi_lots"], 360)
            self.assertEqual(closing["daily_change_oi_lots"], -22)
            self.assertEqual(closing["previous_close_date"], "2026-08-27")
            self.assertEqual(closing["source"], "UPSTOX_DAILY")

    def test_incomplete_live_lot_metadata_does_not_become_zero_totals(self) -> None:
        contracts = self.upstox.option_contracts(KEY)
        contracts[0]["lot_size"] = None
        with patch.object(self.upstox, "option_contracts", return_value=contracts):
            payload = self.get("/api/market/overview", kind="index", symbol=SYMBOL, expiry=EXPIRY.isoformat(), strikes=3).json()
        self.assertEqual(payload["rows"][0]["call_oi"], 1000)
        self.assertIsNone(payload["rows"][0]["call_oi_lots"])
        self.assertIsNone(payload["analytics_lots"]["call_oi"])
        self.assertIsNone(payload["analytics_lots"]["pcr_oi"])
        self.assertEqual(payload["analytics_lots"]["put_oi"], 63)

    def test_history_defaults_to_latest_stored_session(self) -> None:
        sunday = datetime(2026, 8, 30, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        monday = datetime(2026, 8, 31, 9, 10, tzinfo=ZoneInfo("Asia/Kolkata"))
        for moment in (sunday, monday):
            with self.subTest(moment=moment), patch("api.server.now_ist", return_value=moment):
                response = self.get("/api/history", symbol=SYMBOL, expiry=EXPIRY.isoformat(), strikes=5300)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["trading_date"], DAY.isoformat())
            self.assertEqual(len(response.json()["futures"]), 2)

        with patch("api.server.now_ist", return_value=sunday):
            response = self.get(
                "/api/history", symbol=SYMBOL, expiry=EXPIRY.isoformat(), trading_date="2026-08-30"
            )
        self.assertEqual(response.json()["trading_date"], "2026-08-30")
        self.assertEqual(response.json()["futures"], [])

    def test_history_ignores_future_snapshots_when_choosing_default(self) -> None:
        future_day = datetime(2026, 8, 31, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        self.session.add(FuturesSnapshot(
            timestamp=future_day, symbol=SYMBOL, instrument_key="TEST_FUT", expiry=EXPIRY,
            spot_price=Decimal("5302"), futures_ltp=Decimal("5312"), futures_oi=10200,
        ))
        self.session.commit()
        sunday = datetime(2026, 8, 30, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        with patch("api.server.now_ist", return_value=sunday):
            response = self.get("/api/history", symbol=SYMBOL, expiry=EXPIRY.isoformat())
        self.assertEqual(response.json()["trading_date"], DAY.isoformat())

    def test_authentication_and_expiry_validation(self) -> None:
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/assets/app.js").status_code, 200)
        self.assertEqual(self.client.get("/assets/charts.js").status_code, 200)
        self.assertEqual(self.client.get("/assets/vendor/echarts-6.0.0.min.js").status_code, 200)
        self.assertEqual(self.client.get("/assets/enhanced.css").status_code, 200)
        self.assertEqual(self.client.get("/api/instruments", params={"kind": "index"}).status_code, 401)
        self.assertEqual(self.get("/api/instruments", kind="index").status_code, 200)
        self.assertEqual(self.get("/api/expiries", kind="index", symbol=SYMBOL).json()["expiries"], [EXPIRY.isoformat()])
        response = self.get("/api/market/overview", kind="index", symbol=SYMBOL, expiry="2029-01-01")
        self.assertEqual(response.status_code, 422)

    def test_capture_requires_market_session(self) -> None:
        with patch("api.server.is_collection_session", return_value=False):
            response = self.client.post(
                "/api/capture", json={"kind": "index", "symbol": SYMBOL},
                auth=("viewer", "test-password"),
            )
        self.assertEqual(response.status_code, 409)

    def test_closed_market_headlines_use_published_broker_records(self) -> None:
        for contract in self.upstox.option_contracts(KEY):
            size = contract["lot_size"]
            for day, oi in ((DAY - timedelta(days=1), 1000), (DAY, 500)):
                self.session.add(DailyClosingOI(instrument_key=contract["instrument_key"], trading_date=day,
                                               oi=oi, source="UPSTOX_OPTION_DAILY", fetched_at=datetime.now(ZoneInfo("Asia/Kolkata"))))
        self.session.commit()
        with patch("api.server.is_collection_session", return_value=False):
            response=self.get("/api/market/overview",kind="index",symbol=SYMBOL,expiry=EXPIRY.isoformat(),strikes=3)
        self.assertEqual(response.status_code,200,response.text)
        payload=response.json()
        self.assertEqual(payload["oi_mode"],"published_close")
        self.assertEqual(payload["oi_trading_date"],DAY.isoformat())
        self.assertEqual(payload["rows"][1]["call_oi_lots"],10)
        self.assertEqual(payload["rows"][1]["put_oi_lots"],5)
        self.assertEqual(payload["rows"][1]["call_daily_change_oi_lots"],-10)
        self.assertEqual(payload["analytics_lots"]["call_oi"],30)
        self.assertEqual(payload["analytics"]["call_oi"],1500)
        self.assertEqual(payload["rows"][1]["call_quote_oi"],1050)
        self.assertEqual(payload["futures_quote"]["futures_daily_change_oi_lots"],18)

    def test_published_records_do_not_replace_open_market_values(self) -> None:
        for contract in self.upstox.option_contracts(KEY):
            self.session.add(DailyClosingOI(instrument_key=contract['instrument_key'], trading_date=DAY,
                oi=500, source='UPSTOX_OPTION_DAILY', fetched_at=datetime.now(ZoneInfo('Asia/Kolkata'))))
        self.session.add(DailyClosingOI(instrument_key='TEST_FUT', trading_date=DAY,
            oi=9000, source='UPSTOX_DAILY', fetched_at=datetime.now(ZoneInfo('Asia/Kolkata'))))
        self.session.commit()
        with patch('api.server.is_collection_session', return_value=True):
            payload = self.get('/api/market/overview',kind='index',symbol=SYMBOL,expiry=EXPIRY.isoformat(),strikes=3).json()
        self.assertEqual(payload['oi_mode'], 'intraday')
        self.assertEqual(payload['futures_display']['oi_mode'], 'intraday')
        self.assertEqual(payload['futures_display']['futures_daily_change_oi_lots'],18)
        self.assertEqual(payload['rows'][1]['call_daily_change_oi_lots'],3)

    def test_holiday_repeated_quotes_are_excluded_from_default_history(self) -> None:
        calendar={"days":[dict(date="2026-11-10",description="Diwali-Balipratipada",closed_exchanges=["NFO"],open_exchanges=[])]}
        for day in (9,10):
            self.session.add(FuturesSnapshot(timestamp=datetime(2026,11,day,15,40,tzinfo=ZoneInfo("Asia/Kolkata")),
                symbol=SYMBOL,instrument_key="TEST_FUT",expiry=EXPIRY,spot_price=5302,futures_oi=12000))
        self.session.commit()
        with patch("services.market_calendar.calendar_data",return_value=calendar), patch("api.server.now_ist",return_value=datetime(2026,11,10,22,tzinfo=ZoneInfo("Asia/Kolkata"))):
            payload=self.get("/api/history",symbol=SYMBOL,expiry=EXPIRY.isoformat()).json()
            self.assertEqual(payload["trading_date"],"2026-11-09")
            payload=self.get("/api/history",symbol=SYMBOL,expiry=EXPIRY.isoformat(),trading_date="2026-11-10").json()
            self.assertEqual(payload["market_session_status"],"closed")
            self.assertEqual(payload["futures"],[])

    def test_capture_uses_existing_collector(self) -> None:
        moment = datetime(2026, 8, 28, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        result = SimpleNamespace(symbol=SYMBOL, timestamp=moment, futures_rows=1, option_rows=14)
        with patch("api.server.is_collection_session", return_value=True), \
             patch("api.server.now_ist", return_value=moment), \
             patch("api.server._derivative_instruments", return_value=[]), \
             patch("api.server.add_tracked_target") as tracked, \
             patch("api.server.MarketSnapshotCollector") as collector_type:
            collector_type.return_value.collect_index.return_value = result
            response = self.client.post(
                "/api/capture", json={"kind": "index", "symbol": SYMBOL},
                auth=("viewer", "test-password"),
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["option_rows"], 14)
        tracked.assert_called_once_with("index", SYMBOL)
        collector_type.return_value.collect_index.assert_called_once_with(SYMBOL, moment)


if __name__ == "__main__":
    unittest.main()
