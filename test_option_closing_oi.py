import unittest
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api.upstox_client import UpstoxError
from database.models import Base, OptionSnapshot
from services.closing_oi import closing_state, latest_publishable_day
from services.market_session import IST, is_collection_session
from services.market_calendar import trading_day_info, previous_trading_day, quote_trading_day
from services.option_closing_oi import refresh_option_closes, option_closing_states
from services.historical_oi import get_options_daily_change_series

DAY=date(2026,11,9)
EXPIRY=date(2026,11,23)
CONTRACTS=[dict(instrument_key='CE43', strike_price=43, option_type='CE',lot_size=12000),
           dict(instrument_key='PE43', strike_price=43, option_type='PE',lot_size=12000)]
CALENDAR={'days':[
    dict(date='2026-11-08', description='Muhurat',closed_exchanges=[],open_exchanges=[
        dict(exchange='NFO',start_time=int(datetime(2026,11,8,14,20,tzinfo=IST).timestamp()*1000),
             end_time=int(datetime(2026,11,8,15,40,tzinfo=IST).timestamp()*1000))]),
    dict(date='2026-11-10',description='Diwali-Balipratipada',closed_exchanges=['NSE','NFO','BSE','BFO'],open_exchanges=[])]}


class OptionClosingTest(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite+pysqlite://')
        Base.metadata.create_all(self.engine)
        self.session=Session(self.engine)
        self.calendar=patch('services.market_calendar.calendar_data',return_value=CALENDAR)
        self.calendar.start()
        self.client=SimpleNamespace(_get=Mock(return_value={'expiry':'23-11-2026','call_put_oi_data_list':[
            dict(strike_price=43,call_oi=4176000,put_oi=4920000)]}))

    def tearDown(self):
        self.calendar.stop(); self.session.close(); self.engine.dispose()

    def test_options_final_daily_values_differ_from_last_snapshot(self):
        refresh_option_closes(self.session,self.client,'UNDERLYING',EXPIRY,DAY,CONTRACTS)
        self.client._get.return_value['call_put_oi_data_list'][0].update(call_oi=5448000,put_oi=5580000)
        refresh_option_closes(self.session,self.client,'UNDERLYING',EXPIRY,date(2026,11,8),CONTRACTS)
        states=option_closing_states(self.session,CONTRACTS,DAY)
        self.assertEqual(states['CE']['43']['closing_oi_lots'],348)
        self.assertEqual(states['CE']['43']['daily_change_oi_lots'],-106)
        self.assertEqual(states['PE']['43']['closing_oi_lots'],410)
        self.assertEqual(states['PE']['43']['daily_change_oi_lots'],-55)
        self.session.add(OptionSnapshot(timestamp=datetime(2026,11,9,15,40,tzinfo=IST),symbol='SAGILITY',
            underlying_instrument_key='UNDERLYING',expiry=EXPIRY,strike_price=43,option_type='CE',option_instrument_key='CE43',
            lot_size=12000,oi=5388000,daily_change_oi=-999,data_source='LIVE'))
        self.session.flush()
        point=get_options_daily_change_series(self.session,'SAGILITY',DAY,EXPIRY,[43])['CE'][Decimal(43)][-1]
        self.assertEqual(point.oi//12000,449)
        self.assertEqual(point.daily_change_oi//12000,-5)
        self.assertEqual(point.previous_close_date,date(2026,11,8))

    def test_holiday_carried_forward_bulk_response_is_never_saved_as_new_close(self):
        self.assertEqual(refresh_option_closes(self.session,self.client,'UNDERLYING',EXPIRY,date(2026,11,10),CONTRACTS),0)
        self.client._get.assert_not_called()
        self.assertEqual(closing_state(self.session,'CE43',date(2026,11,10),12000)['status'],'pending')

    def test_zero_is_valid_missing_side_is_pending(self):
        self.client._get.return_value['call_put_oi_data_list']=[dict(strike_price=43,call_oi=0)]
        refresh_option_closes(self.session,self.client,'UNDERLYING',EXPIRY,DAY,CONTRACTS)
        self.assertEqual(closing_state(self.session,'CE43',DAY,12000)['closing_oi_lots'],0)
        self.assertEqual(closing_state(self.session,'PE43',DAY,12000)['status'],'pending')

    def test_wrong_expiry_cannot_contaminate_close(self):
        self.client._get.return_value['expiry']='30-11-2026'
        with self.assertRaises(UpstoxError):
            refresh_option_closes(self.session,self.client,'UNDERLYING',EXPIRY,DAY,CONTRACTS)

    def test_calendar_closes_holiday_and_includes_muhurat(self):
        self.assertFalse(is_collection_session(datetime(2026,11,10,10,tzinfo=IST)))
        self.assertTrue(is_collection_session(datetime(2026,11,8,14,25,tzinfo=IST)))
        self.assertFalse(is_collection_session(datetime(2026,11,8,9,15,tzinfo=IST)))
        self.assertEqual(previous_trading_day(DAY),date(2026,11,8))
        self.assertEqual(quote_trading_day(datetime(2026,11,10,22,tzinfo=IST)),DAY)
        self.assertEqual(latest_publishable_day(datetime(2026,11,10,22,tzinfo=IST)),DAY)


if __name__=='__main__': unittest.main()
