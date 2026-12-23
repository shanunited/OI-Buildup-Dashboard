import csv
import io
import unittest
import zipfile
from datetime import date, datetime
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from database.models import Base, FuturesSnapshot
from services.closing_oi import closing_state, store_closing_records
from services.exchange_closing_oi import parse_final_archive, refresh_exchange_futures_closes
from services.historical_oi import get_futures_daily_change_series
from services.market_session import IST

DAY = date(2026, 11, 12)
KEY = "NSE_FO|61701"
CONTRACT = dict(instrument_key=KEY, expiry=date(2026, 11, 23), symbol="SAGILITY", lot_size=12000)


def archive_row(**changes):
    row = dict(TradDt="2026-11-12", Src="NSE", Sgmt="FO", FinInstrmTp="STF", FinInstrmId="61701",
               TckrSymb="SAGILITY", XpryDt="2026-11-23", OpnIntrst="118404000", ClsPric="43.84", NewBrdLotQty="12000")
    row.update(changes)
    csv_text = io.StringIO()
    writer = csv.DictWriter(csv_text, fieldnames=list(row))
    writer.writeheader(); writer.writerow(row)
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("final.csv", csv_text.getvalue())
    return content.getvalue()


class ExchangeClosingTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite://")
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine)

    def tearDown(self):
        self.session.close(); self.engine.dispose()

    def store(self, day, oi, source):
        store_closing_records(self.session, [dict(instrument_key=KEY, trading_date=day, oi=oi,
                              close_price=None, volume=None, source=source)])

    def test_nse_final_matches_minus_25_without_rewriting_observed_oi(self):
        self.store(date(2026, 11, 11), 118704000, "UPSTOX_DAILY")
        self.session.add(FuturesSnapshot(timestamp=datetime(2026, 11, 12, 15, 40, tzinfo=IST),
            symbol="SAGILITY", instrument_key=KEY, expiry=CONTRACT["expiry"], lot_size=12000,
            spot_price=43.71, futures_oi=118824000))
        self.session.flush()
        published = parse_final_archive(archive_row(), DAY)
        with patch("services.exchange_closing_oi.final_futures_records", return_value=published):
            self.assertEqual(refresh_exchange_futures_closes(self.session, [CONTRACT], DAY), 1)
        closing = closing_state(self.session, KEY, DAY, 12000)
        self.assertEqual(closing["closing_oi_lots"], 9867)
        self.assertEqual(closing["daily_change_oi_lots"], -25)
        self.assertEqual(closing["source"], "NSE_FO_FINAL")
        point = get_futures_daily_change_series(self.session, "SAGILITY", DAY)[-1]
        self.assertEqual(point.futures_oi // 12000, 9902)
        self.assertEqual(point.futures_daily_change_oi // 12000, 10)

    def test_broker_daily_refresh_is_not_blocked_by_an_old_exchange_import(self):
        self.store(DAY, 118404000, "NSE_FO_FINAL")
        self.store(DAY, 118824000, "UPSTOX_DAILY")
        self.assertEqual(closing_state(self.session, KEY, DAY, 12000)["closing_oi"], 118824000)
        self.assertEqual(closing_state(self.session, KEY, DAY, 12000)["source"], "UPSTOX_DAILY")
        self.store(DAY, 118392000, "NSE_FO_FINAL")
        self.assertEqual(closing_state(self.session, KEY, DAY, 12000)["closing_oi"], 118392000)

    def test_date_and_quantity_validation(self):
        for changes in (dict(TradDt="2026-11-11"), dict(OpnIntrst="nan"), dict(OpnIntrst="-1"), dict(OpnIntrst="1.5"), dict(NewBrdLotQty="0"), dict(Src="OTHER")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                parse_final_archive(archive_row(**changes), DAY)
        self.assertEqual(parse_final_archive(archive_row(OpnIntrst="0"), DAY)[(KEY, CONTRACT["expiry"])]["oi"], 0)

    def test_expiry_symbol_and_lot_size_must_match(self):
        published = parse_final_archive(archive_row(), DAY)
        for changes in (dict(expiry=date(2026, 12, 29)), dict(symbol="OTHER"), dict(lot_size=100)):
            with self.subTest(changes=changes), patch("services.exchange_closing_oi.final_futures_records", return_value=published):
                self.assertEqual(refresh_exchange_futures_closes(self.session, [{**CONTRACT, **changes}], DAY), 0)

    def test_unavailable_exchange_does_not_manufacture_close(self):
        with patch("services.exchange_closing_oi.final_futures_records", return_value={}):
            self.assertEqual(refresh_exchange_futures_closes(self.session, [CONTRACT], DAY), 0)
        self.assertEqual(closing_state(self.session, KEY, DAY, 12000)["status"], "pending")


if __name__ == "__main__":
    unittest.main()
