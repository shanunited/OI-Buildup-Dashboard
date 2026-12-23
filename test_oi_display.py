import unittest
from datetime import date, datetime
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api.upstox_client import UpstoxError
from database.models import Base, DailyClosingOI
from services.market_session import IST
from services.oi_display import futures_display_state
from services.oi_units import with_oi_lots

DAY = date(2026,11,13)
KEY = 'NSE_FO|61482'


class DisplayOITest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite+pysqlite://')
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine)
        self.calendar = patch('services.market_calendar.calendar_data', return_value={})
        self.calendar.start()
        self.clock = patch('services.closing_oi.now_ist', return_value=datetime(2026, 11, 13, 19, tzinfo=IST))
        self.clock.start()
        self.client = Mock()
        self.client.historical_candles.return_value = []
        self.quote = with_oi_lots(dict(symbol='ALKEM',contract_symbol='ALKEM26NOVFUT',
            instrument_key=KEY,expiry=date(2026,11,23),trading_date=DAY,lot_size=125,
            futures_oi=1928375,futures_daily_change_oi=96625,previous_close_oi=1831750,
            previous_close_date=date(2026,11,12),spot_price=5114.,futures_price=5130.,
            data_source='UPSTOX_QUOTE_V3',status='available'))

    def tearDown(self):
        self.clock.stop()
        self.calendar.stop()
        self.session.close()
        self.engine.dispose()

    def store(self, day, oi, source='UPSTOX_DAILY'):
        self.session.add(DailyClosingOI(instrument_key=KEY,trading_date=day,oi=oi,
            close_price=5128,source=source,fetched_at=datetime.now(IST)))
        self.session.flush()

    def published(self):
        self.store(date(2026,11,12),1831750)
        self.store(DAY,1794250)

    def test_alkem_published_close_replaces_stale_quote_after_market(self):
        self.published()
        result=futures_display_state(self.session,self.client,self.quote,False)
        self.assertEqual(result['futures_oi_lots'],14354)
        self.assertEqual(result['previous_close_oi_lots'],14654)
        self.assertEqual(result['futures_daily_change_oi_lots'],-300)
        self.assertEqual(result['oi_mode'],'published_close')
        self.assertEqual(result['futures_price'],5128)
        self.assertEqual(self.quote['futures_daily_change_oi_lots'],773)
        self.client.historical_candles.assert_not_called()

    def test_live_trading_uses_quote_even_when_close_is_cached(self):
        self.published()
        result=futures_display_state(self.session,self.client,self.quote,True)
        self.assertEqual(result['futures_daily_change_oi_lots'],773)
        self.assertEqual(result['oi_mode'],'intraday')
        self.client.historical_candles.assert_not_called()

    def test_missing_close_stays_provisional_and_retries_broker(self):
        result=futures_display_state(self.session,self.client,self.quote,False)
        self.assertEqual(result['oi_mode'],'last_broker_quote')
        self.assertEqual(result['futures_daily_change_oi_lots'],773)
        self.client.historical_candles.assert_called_once()

    def test_new_broker_daily_record_is_picked_up_without_restart(self):
        self.client.historical_candles.return_value=[
            ['2026-11-13T00:00:00+05:30',5303,5303,5100,5128,499125,1794250],
            ['2026-11-12T00:00:00+05:30',5422,5422,5169,5327,1611500,1831750]]
        result=futures_display_state(self.session,self.client,self.quote,False)
        self.assertEqual(result['oi_mode'],'published_close')
        self.assertEqual(result['futures_daily_change_oi_lots'],-300)

    def test_wrong_session_close_is_never_selected(self):
        self.store(date(2026,11,12),1794250)
        result=futures_display_state(self.session,self.client,self.quote,False)
        self.assertEqual(result['oi_mode'],'last_broker_quote')

    def test_missing_previous_session_does_not_create_multi_day_delta(self):
        self.store(date(2026,11,11),1831750)
        self.store(DAY,1794250)
        result=futures_display_state(self.session,self.client,self.quote,False)
        self.assertEqual(result['futures_oi_lots'],14354)
        self.assertIsNone(result['futures_daily_change_oi_lots'])
        self.assertIsNone(result['previous_close_oi_lots'])

    def test_zero_published_oi_is_valid(self):
        self.store(date(2026,11,12),125)
        self.store(DAY,0)
        result=futures_display_state(self.session,self.client,self.quote,False)
        self.assertEqual(result['futures_oi_lots'],0)
        self.assertEqual(result['futures_daily_change_oi_lots'],-1)

    def test_broker_failure_does_not_block_provisional_quote(self):
        self.client.historical_candles.side_effect=UpstoxError('Unavailable')
        result=futures_display_state(self.session,self.client,self.quote,False)
        self.assertEqual(result['oi_mode'],'last_broker_quote')

    def test_nse_cache_is_not_used_as_a_broker_close(self):
        self.store(DAY,1794250,'NSE_FO_FINAL')
        result=futures_display_state(self.session,self.client,self.quote,False)
        self.assertEqual(result['oi_mode'],'last_broker_quote')


if __name__=='__main__':
    unittest.main()
