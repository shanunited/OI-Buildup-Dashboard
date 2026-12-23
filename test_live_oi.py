"""Broker live baselines must survive delayed or differing daily closing data."""
import unittest
from datetime import date, datetime
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api.upstox_client import UpstoxClient, UpstoxError
from database.models import Base, FuturesSnapshot, DailyClosingOI, OptionSnapshot, Instrument
from services.historical_oi import get_futures_daily_change_series, get_options_daily_change_series
from services.live_oi import quote_oi_change, live_futures_state
from services.market_session import IST
from services.option_closing_oi import option_metadata
from services.snapshot_collector import MarketSnapshotCollector

DAY = date(2026, 11, 12)
KEY = 'NSE_FO|61701'


class LiveOITest(unittest.TestCase):
    def test_collector_persists_native_baselines_without_daily_history_requests(self):
        client = Mock()
        client.option_contracts.return_value = [dict(instrument_key='CE', lot_size=12000, expiry='2026-11-23')]
        client.option_chain.return_value = [dict(strike_price=44, call_options=dict(instrument_key='CE',
            market_data=dict(oi=12000, prev_oi=0, ltp=1, volume=12000)))]
        moment = datetime(2026, 11, 12, 10, tzinfo=IST)
        quote = dict(oi=118824000, previous_oi=118704000, last_price=43.9,
                     ohlc={'ts': int(moment.timestamp() * 1000)})
        collector = MarketSnapshotCollector(client, [])
        with patch('services.option_chain.date') as clock, patch('services.snapshot_collector.session_scope'), patch('services.snapshot_collector.SnapshotRepository') as repo:
            clock.today.return_value = DAY
            for previous in (118704000, None):
                quote['previous_oi'] = previous
                collector._collect_underlying(dict(instrument_key='SPOT', symbol='SAGILITY', name='Sagility', exchange='NSE'),
                    dict(instrument_key=KEY, lot_size=12000, parsed_expiry=date(2026,11,23)), moment, 'EQUITY',
                    {KEY: quote, 'SPOT': dict(last_price=43.71)})
                saved = repo.return_value.add_futures_snapshot.call_args.kwargs
                self.assertEqual(saved['futures_daily_change_oi'], 120000 if previous is not None else None)
                self.assertEqual(saved['data_source'], 'LIVE_V3')
                option = repo.return_value.add_option_snapshot.call_args.kwargs
                self.assertEqual(option['daily_change_oi'], 12000)
                self.assertEqual(option['data_source'], 'LIVE_V3_CHAIN')
            client.historical_candles.assert_not_called()

    def test_current_quote_and_previous_oi_support_negative_zero_and_missing(self):
        self.assertEqual(quote_oi_change({'oi': 118404000, 'previous_oi': 118704000}), (118404000, 118704000, -300000))
        self.assertEqual(quote_oi_change({'oi': 0, 'previous_oi': 0}), (0, 0, 0))
        for value in (None, -1, 'nan', '1.5'):
            self.assertIsNone(quote_oi_change({'oi': 12000, 'previous_oi': value})[2])

    def test_v3_quote_is_used_instead_of_historical_requests(self):
        client = UpstoxClient('test-token')
        client._get = Mock(return_value={'exchange:symbol': {'instrument_token': KEY, 'oi': 12000, 'previous_oi': 0}})
        self.assertEqual(client.full_quotes([KEY])[KEY]['previous_oi'], 0)
        self.assertEqual(client._get.call_args.args[0], '/v3/market-quote/quotes')

    def test_option_contract_cache_expires_and_can_refresh_for_new_strikes(self):
        client = UpstoxClient('test-token')
        client._get = Mock(side_effect=[[{'instrument_key': 'old'}], [{'instrument_key': 'new'}], [{'instrument_key': 'newer'}]])
        with patch('api.upstox_client.monotonic', return_value=10000):
            self.assertEqual(client.option_contracts('underlying')[0]['instrument_key'], 'old')
            client.option_contracts('underlying')
        self.assertEqual(client._get.call_count, 1)
        with patch('api.upstox_client.monotonic', return_value=14000):
            self.assertEqual(client.option_contracts('underlying')[0]['instrument_key'], 'new')
            self.assertEqual(client.option_contracts('underlying', force_refresh=True)[0]['instrument_key'], 'newer')

    def test_exact_contract_current_previous_units_and_session_are_returned(self):
        quote = dict(instrument_token=KEY, symbol='SAGILITY26NOVFUT', oi=118824000, previous_oi=118704000,
                     last_price=43.9, ohlc={'ts': int(datetime(2026, 11, 12, tzinfo=IST).timestamp()*1000)})
        client = Mock()
        client.full_quotes.return_value = {KEY: quote, 'SPOT': {'last_price': 43.71}}
        underlying = dict(symbol='SAGILITY', instrument_key='SPOT')
        future = dict(instrument_key=KEY, trading_symbol='SAGILITY FUT 23 NOV 26', parsed_expiry=date(2026, 11, 23), lot_size=12000)
        with patch('services.market_calendar.calendar_data', return_value={}):
            state = live_futures_state(client, underlying, future, datetime(2026, 11, 12, 10, tzinfo=IST))
            self.assertEqual(state['futures_oi_lots'], 9902)
            self.assertEqual(state['previous_close_oi_lots'], 9892)
            self.assertEqual(state['futures_daily_change_oi_lots'], 10)
            self.assertEqual(state['contract_symbol'], 'SAGILITY26NOVFUT')
            self.assertEqual(state['previous_close_date'], date(2026, 11, 11))
            # A new retrieval timestamp must not relabel yesterday's OI as today's.
            state = live_futures_state(client, underlying, future, datetime(2026, 11, 13, 10, tzinfo=IST))
            self.assertEqual(state['status'], 'unavailable')
            self.assertIsNone(state['futures_daily_change_oi_lots'])
            quote['instrument_token'] = 'WRONG'
            with self.assertRaises(UpstoxError):
                live_futures_state(client, underlying, future, datetime(2026, 11, 12, 10, tzinfo=IST))

    def test_saved_v3_baseline_is_not_overwritten_by_a_different_daily_record(self):
        engine = create_engine('sqlite+pysqlite://')
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(FuturesSnapshot(timestamp=datetime(2026, 11, 12, 10, tzinfo=IST), symbol='SAGILITY',
                instrument_key=KEY, expiry=date(2026, 11, 23), lot_size=12000, spot_price=43.71,
                futures_oi=118824000, futures_daily_change_oi=120000, data_source='LIVE_V3'))
            session.add(DailyClosingOI(instrument_key=KEY, trading_date=date(2026, 11, 11), oi=100000000,
                                       source='NSE_FO_FINAL', fetched_at=datetime.now(IST)))
            session.flush()
            point = get_futures_daily_change_series(session, 'SAGILITY', DAY)[-1]
            self.assertEqual(point.futures_daily_change_oi, 120000)
            self.assertEqual(point.previous_close_oi, 118704000)
            self.assertEqual(point.oi_baseline_source, 'UPSTOX_QUOTE_PREVIOUS_OI')
        engine.dispose()

    def test_option_metadata_coalesces_missing_lots_without_duplicate_overwrite(self):
        engine = create_engine('sqlite+pysqlite://')
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Instrument(instrument_key='CE', symbol='SAGILITY', name='SAGILITY CE', exchange='NSE', instrument_type='CE', lot_size=12000))
            for minute, size in ((0, None), (5, 12000)):
                session.add(OptionSnapshot(timestamp=datetime(2026, 11, 12, 10, minute, tzinfo=IST), symbol='SAGILITY',
                    option_instrument_key='CE', underlying_instrument_key='SPOT', expiry=date(2026, 11, 23),
                    strike_price=44, option_type='CE', lot_size=size))
            session.flush()
            rows = option_metadata(session, 'SAGILITY', date(2026, 11, 23), [44])
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['lot_size'], 12000)
        engine.dispose()

    def test_native_option_chain_change_survives_a_conflicting_daily_baseline(self):
        engine = create_engine('sqlite+pysqlite://')
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(OptionSnapshot(timestamp=datetime(2026, 11, 12, 10, tzinfo=IST), symbol='SAGILITY',
                option_instrument_key='CE', underlying_instrument_key='SPOT', expiry=date(2026,11,23),
                strike_price=44, option_type='CE', lot_size=12000, oi=9444000,
                daily_change_oi=204000, data_source='LIVE_V3_CHAIN'))
            session.add(DailyClosingOI(instrument_key='CE', trading_date=date(2026,11,11), oi=12000,
                                       source='UPSTOX_OPTION_DAILY', fetched_at=datetime.now(IST)))
            session.flush()
            with patch('services.market_calendar.calendar_data', return_value={}):
                point = list(get_options_daily_change_series(session, 'SAGILITY', DAY, date(2026,11,23), [44])['CE'].values())[0][-1]
            self.assertEqual(point.daily_change_oi, 204000)
            self.assertEqual(point.oi_baseline_source, 'UPSTOX_PREV_OI')
        engine.dispose()


if __name__ == '__main__':
    unittest.main()
