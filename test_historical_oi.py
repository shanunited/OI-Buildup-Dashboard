"""PostgreSQL verification for 5m/15m rolling OI calculations."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import delete

from database.connection import session_scope
from database.models import DailyClosingOI, FuturesSnapshot, OptionSnapshot
from database.repositories import SnapshotRepository
from components.futures_chart import futures_history_chart
from components.futures_time_charts import futures_oi_time_chart, futures_price_time_chart, spot_price_time_chart
from components.oi_time_charts import futures_daily_change_oi_time_chart, option_daily_change_oi_time_chart
from services.futures_analysis import classify_futures_build_up
from services.historical_oi import get_futures_change, get_futures_daily_change_series, get_futures_history, get_futures_rolling_series, get_option_rolling_series, get_options_daily_change_series, get_rolling_oi_change


def main() -> int:
    suffix = uuid4().hex[:10]
    symbol = f"ALKEM_TEST_{suffix}"
    future_key = f"TEST_FUT|{suffix}"
    call_key = f"TEST_CE|{suffix}"
    put_key = f"TEST_PE|{suffix}"
    expiry = date(2026, 9, 24)
    start = datetime(2026, 8, 28, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    option_oi = [10000, 9800, 9500, 9100]
    option_ltp = [164, 166, 170, 174]
    put_oi = [18000, 19000, 20500, 22500]
    put_ltp = [114, 112, 110, 107]
    futures_price = [5290, 5294, 5297, 5302]
    futures_oi = [100000, 102000, 104000, 106000]
    futures_daily_change_oi = [500, 1200, 1800, 2800]
    official_daily_changes = [1000, 3000, 5000, 7000]
    call_daily_change_oi = [1500, 2200, 3400, 2800]
    put_daily_change_oi = [-100, -200, -150, 50]

    with session_scope() as session:
        session.add(DailyClosingOI(instrument_key=future_key, trading_date=start.date() - timedelta(days=1),
                                   oi=99000, source="UPSTOX_DAILY", fetched_at=start))
        repository = SnapshotRepository(session)
        for index in range(4):
            timestamp = start + timedelta(minutes=index * 5)
            repository.add_futures_snapshot(timestamp=timestamp, symbol=symbol, instrument_key=future_key, expiry=expiry, spot_price=Decimal("5291.40"), futures_ltp=Decimal(futures_price[index]), futures_oi=futures_oi[index], futures_daily_change_oi=futures_daily_change_oi[index], futures_volume=180000 + index * 1000)
            repository.add_option_snapshot(timestamp=timestamp, symbol=symbol, underlying_instrument_key=f"TEST_EQ|{suffix}", expiry=expiry, strike_price=Decimal("5300"), option_type="CE", option_instrument_key=call_key, ltp=Decimal(option_ltp[index]), oi=option_oi[index], daily_change_oi=call_daily_change_oi[index], volume=7000 + index * 100)
            repository.add_option_snapshot(timestamp=timestamp, symbol=symbol, underlying_instrument_key=f"TEST_EQ|{suffix}", expiry=expiry, strike_price=Decimal("5300"), option_type="PE", option_instrument_key=put_key, ltp=Decimal(put_ltp[index]), oi=put_oi[index], daily_change_oi=put_daily_change_oi[index], volume=9000 + index * 100)

    with session_scope() as session:
        at_1015 = start + timedelta(minutes=15)
        option_5m = get_rolling_oi_change(session, symbol, 5300, "CE", at_1015, 5, expiry=expiry)
        option_15m = get_rolling_oi_change(session, symbol, 5300, "CE", at_1015, 15, expiry=expiry)
        option_open = get_rolling_oi_change(session, symbol, 5300, "CE", at_1015, None, expiry=expiry)
        future_5m = get_futures_change(session, symbol, at_1015, 5, expiry=expiry)
        future_15m = get_futures_change(session, symbol, at_1015, 15, expiry=expiry)
        missing_30m = get_rolling_oi_change(session, symbol, 5300, "CE", at_1015, 30, expiry=expiry)
        history_5m = get_futures_history(session, symbol, start.date(), 5)
        history_15m = get_futures_history(session, symbol, start.date(), 15)
        futures_series = get_futures_rolling_series(session, symbol, start.date(), 15)
        call_series = get_option_rolling_series(session, symbol, start.date(), expiry, [5300], "CE", 15)
        put_series = get_option_rolling_series(session, symbol, start.date(), expiry, [5300], "PE", 15)
        futures_daily_series = get_futures_daily_change_series(session, symbol, start.date(), 5)
        options_daily_series = get_options_daily_change_series(session, symbol, start.date(), expiry, [5300], 5)
        assert option_5m and option_5m.rolling_change_oi == -400
        assert option_15m and option_15m.rolling_change_oi == -900
        assert option_open and option_open.rolling_change_oi == -900
        assert future_5m and future_5m.oi_change == 2000 and future_5m.price_change == Decimal("5.0000")
        assert future_15m and future_15m.oi_change == 6000 and future_15m.price_change == Decimal("12.0000")
        assert missing_30m is None
        assert len(history_5m) == 4 and history_5m[-1].oi_change == 2000
        assert history_5m[-1].classification == "Long Buildup"
        assert history_15m[-1].oi_change == 6000 and history_15m[-1].price_change == Decimal("12.0000")
        figure = futures_history_chart("ALKEM", history_5m, "5 min")
        assert len(figure.data) >= 2 and figure.layout.yaxis2.overlaying == "y"
        assert len(futures_series) == 1 and futures_series[0].delta_oi == 6000
        assert futures_series[0].current_oi == 106000 and futures_series[0].previous_oi == 100000
        assert len(call_series[Decimal("5300")]) == 1 and call_series[Decimal("5300")][0].delta_oi == -900
        assert call_series[Decimal("5300")][0].current_oi == 9100 and call_series[Decimal("5300")][0].previous_oi == 10000
        assert len(put_series[Decimal("5300")]) == 1 and put_series[Decimal("5300")][0].delta_oi == 4500
        assert put_series[Decimal("5300")][0].current_oi == 22500 and put_series[Decimal("5300")][0].previous_oi == 18000
        assert [point.futures_daily_change_oi for point in futures_daily_series] == official_daily_changes
        assert [point.daily_change_oi for point in options_daily_series["CE"][Decimal("5300")]] == call_daily_change_oi
        assert [point.daily_change_oi for point in options_daily_series["PE"][Decimal("5300")]] == put_daily_change_oi
        assert list(futures_daily_change_oi_time_chart(futures_daily_series).data[0].y) == official_daily_changes
        assert list(option_daily_change_oi_time_chart(options_daily_series["CE"], "CE", 5300).data[0].y) == call_daily_change_oi
        assert list(option_daily_change_oi_time_chart(options_daily_series["PE"], "PE", 5300).data[0].y) == put_daily_change_oi
        assert len(spot_price_time_chart(futures_daily_series).data[0].y) == 4
        assert list(futures_price_time_chart(futures_daily_series).data[1].y) == futures_price
        assert list(futures_oi_time_chart(futures_daily_series).data[1].y) == futures_oi
        session.execute(delete(OptionSnapshot).where(OptionSnapshot.option_instrument_key.in_([call_key, put_key])))
        session.execute(delete(FuturesSnapshot).where(FuturesSnapshot.instrument_key == future_key))
        session.execute(delete(DailyClosingOI).where(DailyClosingOI.instrument_key == future_key))

    print("Historical OI PostgreSQL test: PASS")
    print("Option 5m Change OI: -400")
    print("Option 15m Change OI: -900")
    print("Futures 5m: Price +5, OI +2,000")
    print("Futures 15m: Price +12, OI +6,000")
    print("Session rolling series: Futures +6,000, CE -900, PE +4,500")
    print("Daily Change OI series: Futures +500/+1,200/+1,800/+2,800")
    print("Daily Change OI chart does not plot previous 5-minute OI differences.")
    print("Missing 30m history returned None (not zero).")
    expected = ["Long Buildup", "Short Buildup", "Short Covering", "Long Unwinding"]
    inputs = [(1, 1), (-1, 1), (1, -1), (-1, -1)]
    assert [classify_futures_build_up(*item).classification for item in inputs] == expected
    assert classify_futures_build_up(None, 1).classification == "Insufficient historical data"
    assert classify_futures_build_up(0, 1).classification == "No Clear Buildup"
    print("All futures buildup classifications: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
