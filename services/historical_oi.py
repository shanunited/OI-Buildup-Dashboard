from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from database.models import FuturesSnapshot, OptionSnapshot
from services.market_session import IST, MARKET_CLOSE, MARKET_OPEN
from services.closing_oi import previous_daily_close
from services.market_calendar import previous_trading_day


@dataclass(frozen=True)
class OptionOIChange:
    current_timestamp: datetime
    baseline_timestamp: datetime
    current_oi: int
    baseline_oi: int
    rolling_change_oi: int
    rolling_change_percent: float | None
    current_ltp: Decimal | None
    baseline_ltp: Decimal | None
    price_change: Decimal | None
    current_volume: int | None


@dataclass(frozen=True)
class FuturesChange:
    current_timestamp: datetime
    baseline_timestamp: datetime
    current_price: Decimal | None
    baseline_price: Decimal | None
    price_change: Decimal | None
    price_change_percent: float | None
    current_oi: int | None
    baseline_oi: int | None
    oi_change: int | None
    oi_change_percent: float | None
    current_volume: int | None


@dataclass(frozen=True)
class FuturesHistoryPoint:
    timestamp: datetime
    lot_size: int | None
    spot_price: Decimal
    futures_price: Decimal | None
    futures_oi: int | None
    futures_volume: int | None
    price_change: Decimal | None
    price_change_percent: float | None
    oi_change: int | None
    oi_change_percent: float | None
    classification: str
    classification_color: str
    expiry: date


@dataclass(frozen=True)
class FuturesRollingPoint:
    timestamp: datetime
    expiry: date
    lot_size: int | None
    baseline_timestamp: datetime
    current_oi: int | None
    previous_oi: int | None
    delta_oi: int | None
    delta_oi_pct: float | None
    current_price: Decimal | None
    previous_price: Decimal | None
    price_change: Decimal | None
    price_change_pct: float | None
    volume: int | None
    classification: str
    classification_color: str


@dataclass(frozen=True)
class OptionRollingPoint:
    timestamp: datetime
    expiry: date
    lot_size: int | None
    baseline_timestamp: datetime
    strike_price: Decimal
    option_type: str
    current_oi: int
    previous_oi: int
    delta_oi: int
    delta_oi_pct: float | None
    current_ltp: Decimal | None
    previous_ltp: Decimal | None
    price_change: Decimal | None
    price_change_pct: float | None
    volume: int | None
    positioning: str
    positioning_color: str


@dataclass(frozen=True)
class FuturesDailyChangePoint:
    timestamp: datetime
    lot_size: int | None
    data_source: str
    spot_price: Decimal
    spot_volume: int | None
    futures_price: Decimal | None
    futures_oi: int | None
    futures_daily_change_oi: int | None
    futures_volume: int | None
    futures_premium: Decimal | None
    expiry: date
    previous_close_date: date | None = None
    previous_close_oi: int | None = None
    oi_baseline_source: str | None = None
    instrument_key: str | None = None


@dataclass(frozen=True)
class OptionDailyChangePoint:
    timestamp: datetime
    expiry: date
    lot_size: int | None
    strike_price: Decimal
    option_type: str
    oi: int | None
    daily_change_oi: int | None
    ltp: Decimal | None
    previous_snapshot_ltp: Decimal | None
    price_change_since_previous_snapshot: Decimal | None
    volume: int | None
    instrument_key: str | None = None
    previous_close_date: date | None = None
    oi_baseline_source: str | None = None


def _percent(change: int | Decimal | None, baseline: int | Decimal | None) -> float | None:
    if change is None or baseline in (None, 0):
        return None
    return float(Decimal(change) / Decimal(baseline) * 100)


def _session_bounds(moment: datetime) -> tuple[datetime, datetime]:
    local = moment.astimezone(IST)
    start = datetime.combine(local.date(), MARKET_OPEN, tzinfo=IST)
    end = datetime.combine(local.date(), MARKET_CLOSE, tzinfo=IST)
    return start, end


def _sampled(timestamp: datetime, start: datetime, minutes: int | None) -> bool:
    sample_minutes = minutes or 15
    elapsed = int((timestamp - start).total_seconds() // 60)
    return elapsed > 0 and elapsed % sample_minutes == 0


def _sampled_daily(timestamp: datetime, start: datetime, sampling_minutes: int) -> bool:
    elapsed = int((timestamp - start).total_seconds() // 60)
    return elapsed >= 0 and elapsed % sampling_minutes == 0


def _find_baseline_by_time(snapshots: list, index: int, minutes: int | None, tolerance_minutes: int):
    if index <= 0:
        return None
    if minutes is None:
        return snapshots[0]
    target = snapshots[index].timestamp - timedelta(minutes=minutes)
    earliest = target - timedelta(minutes=tolerance_minutes)
    for candidate in reversed(snapshots[:index]):
        if candidate.timestamp <= target:
            return candidate if candidate.timestamp >= earliest else None
    return None


def _current_option_query(
    symbol: str, strike: Decimal, option_type: str, timestamp: datetime, expiry: date | None
) -> Select[tuple[OptionSnapshot]]:
    conditions = [
        OptionSnapshot.symbol == symbol,
        OptionSnapshot.strike_price == strike,
        OptionSnapshot.option_type == option_type,
        OptionSnapshot.timestamp <= timestamp,
    ]
    if expiry is not None:
        conditions.append(OptionSnapshot.expiry == expiry)
    return select(OptionSnapshot).where(*conditions).order_by(OptionSnapshot.timestamp.desc()).limit(1)


def get_rolling_oi_change(
    session: Session,
    symbol: str,
    strike: int | float | Decimal,
    option_type: str,
    timestamp: datetime,
    minutes: int | None,
    *,
    expiry: date | None = None,
    tolerance_minutes: int = 6,
) -> OptionOIChange | None:
    """Calculate database-derived rolling OI change; ``minutes=None`` means since open."""
    side = option_type.upper()
    if side not in {"CE", "PE"}:
        raise ValueError("option_type must be CE or PE.")
    if minutes is not None and minutes <= 0:
        raise ValueError("minutes must be positive or None for Since Open.")
    current = session.scalar(_current_option_query(symbol, Decimal(str(strike)), side, timestamp, expiry))
    if current is None or current.oi is None:
        return None

    open_time, _ = _session_bounds(current.timestamp)
    contract_conditions = [
        OptionSnapshot.symbol == symbol,
        OptionSnapshot.strike_price == Decimal(str(strike)),
        OptionSnapshot.option_type == side,
        OptionSnapshot.timestamp >= open_time,
        OptionSnapshot.timestamp < current.timestamp,
        OptionSnapshot.oi.is_not(None),
    ]
    if expiry is not None:
        contract_conditions.append(OptionSnapshot.expiry == expiry)

    if minutes is None:
        baseline_query = select(OptionSnapshot).where(*contract_conditions).order_by(OptionSnapshot.timestamp.asc()).limit(1)
    else:
        target = current.timestamp - timedelta(minutes=minutes)
        earliest = target - timedelta(minutes=tolerance_minutes)
        baseline_query = select(OptionSnapshot).where(
            *contract_conditions,
            OptionSnapshot.timestamp <= target,
            OptionSnapshot.timestamp >= earliest,
        ).order_by(OptionSnapshot.timestamp.desc()).limit(1)
    baseline = session.scalar(baseline_query)
    if baseline is None or baseline.oi is None:
        return None

    oi_change = current.oi - baseline.oi
    price_change = None if current.ltp is None or baseline.ltp is None else current.ltp - baseline.ltp
    return OptionOIChange(
        current.timestamp, baseline.timestamp, current.oi, baseline.oi, oi_change,
        _percent(oi_change, baseline.oi), current.ltp, baseline.ltp, price_change, current.volume,
    )


def get_futures_change(
    session: Session,
    symbol: str,
    timestamp: datetime,
    minutes: int | None,
    *,
    expiry: date | None = None,
    tolerance_minutes: int = 6,
) -> FuturesChange | None:
    """Calculate futures price/OI movement; ``minutes=None`` means since open."""
    if minutes is not None and minutes <= 0:
        raise ValueError("minutes must be positive or None for Since Open.")
    conditions = [FuturesSnapshot.symbol == symbol, FuturesSnapshot.timestamp <= timestamp]
    if expiry is not None:
        conditions.append(FuturesSnapshot.expiry == expiry)
    current = session.scalar(select(FuturesSnapshot).where(*conditions).order_by(FuturesSnapshot.timestamp.desc()).limit(1))
    if current is None:
        return None
    open_time, _ = _session_bounds(current.timestamp)
    baseline_conditions = [
        FuturesSnapshot.symbol == symbol,
        FuturesSnapshot.instrument_key == current.instrument_key,
        FuturesSnapshot.timestamp >= open_time,
        FuturesSnapshot.timestamp < current.timestamp,
    ]
    if expiry is not None:
        baseline_conditions.append(FuturesSnapshot.expiry == expiry)
    if minutes is None:
        query = select(FuturesSnapshot).where(*baseline_conditions).order_by(FuturesSnapshot.timestamp.asc()).limit(1)
    else:
        target = current.timestamp - timedelta(minutes=minutes)
        query = select(FuturesSnapshot).where(
            *baseline_conditions,
            FuturesSnapshot.timestamp <= target,
            FuturesSnapshot.timestamp >= target - timedelta(minutes=tolerance_minutes),
        ).order_by(FuturesSnapshot.timestamp.desc()).limit(1)
    baseline = session.scalar(query)
    if baseline is None:
        return None
    price_change = None if current.futures_ltp is None or baseline.futures_ltp is None else current.futures_ltp - baseline.futures_ltp
    oi_change = None if current.futures_oi is None or baseline.futures_oi is None else current.futures_oi - baseline.futures_oi
    return FuturesChange(
        current.timestamp, baseline.timestamp, current.futures_ltp, baseline.futures_ltp,
        price_change, _percent(price_change, baseline.futures_ltp), current.futures_oi,
        baseline.futures_oi, oi_change, _percent(oi_change, baseline.futures_oi), current.futures_volume,
    )


def get_futures_history(
    session: Session,
    symbol: str,
    trading_date: date,
    minutes: int | None,
    *,
    tolerance_minutes: int = 6,
) -> list[FuturesHistoryPoint]:
    """Load one session/contract and calculate rolling changes without N+1 queries."""
    if minutes is not None and minutes <= 0:
        raise ValueError("minutes must be positive or None for Since Open.")
    start = datetime.combine(trading_date, MARKET_OPEN, tzinfo=IST)
    end = datetime.combine(trading_date, MARKET_CLOSE, tzinfo=IST)
    latest = session.scalar(
        select(FuturesSnapshot)
        .where(FuturesSnapshot.symbol == symbol, FuturesSnapshot.timestamp >= start, FuturesSnapshot.timestamp <= end)
        .order_by(FuturesSnapshot.timestamp.desc())
        .limit(1)
    )
    if latest is None:
        return []
    snapshots = list(session.scalars(
        select(FuturesSnapshot)
        .where(
            FuturesSnapshot.symbol == symbol,
            FuturesSnapshot.instrument_key == latest.instrument_key,
            FuturesSnapshot.timestamp >= start,
            FuturesSnapshot.timestamp <= end,
        )
        .order_by(FuturesSnapshot.timestamp)
    ))
    points: list[FuturesHistoryPoint] = []
    from services.futures_analysis import classify_futures_build_up

    for index, current in enumerate(snapshots):
        baseline = None
        if minutes is None:
            if index > 0:
                baseline = snapshots[0]
        else:
            target = current.timestamp - timedelta(minutes=minutes)
            earliest = target - timedelta(minutes=tolerance_minutes)
            for candidate in reversed(snapshots[:index]):
                if candidate.timestamp <= target:
                    if candidate.timestamp >= earliest:
                        baseline = candidate
                    break
        price_change = None
        oi_change = None
        if baseline is not None:
            if current.futures_ltp is not None and baseline.futures_ltp is not None:
                price_change = current.futures_ltp - baseline.futures_ltp
            if current.futures_oi is not None and baseline.futures_oi is not None:
                oi_change = current.futures_oi - baseline.futures_oi
        positioning = classify_futures_build_up(price_change, oi_change)
        points.append(FuturesHistoryPoint(
            timestamp=current.timestamp,
            lot_size=current.lot_size,
            spot_price=current.spot_price,
            futures_price=current.futures_ltp,
            futures_oi=current.futures_oi,
            futures_volume=current.futures_volume,
            price_change=price_change,
            price_change_percent=_percent(price_change, baseline.futures_ltp if baseline else None),
            oi_change=oi_change,
            oi_change_percent=_percent(oi_change, baseline.futures_oi if baseline else None),
            classification=positioning.classification,
            classification_color=positioning.color,
            expiry=current.expiry,
        ))
    return points


def get_futures_rolling_series(
    session: Session,
    symbol: str,
    trading_date: date,
    minutes: int | None,
    *,
    tolerance_minutes: int = 6,
) -> list[FuturesRollingPoint]:
    """Return sampled session futures OI deltas from one database query."""
    if minutes is not None and minutes <= 0:
        raise ValueError("minutes must be positive or None for Since Open.")
    start = datetime.combine(trading_date, MARKET_OPEN, tzinfo=IST)
    end = datetime.combine(trading_date, MARKET_CLOSE, tzinfo=IST)
    latest = session.scalar(
        select(FuturesSnapshot)
        .where(FuturesSnapshot.symbol == symbol, FuturesSnapshot.timestamp >= start, FuturesSnapshot.timestamp <= end)
        .order_by(FuturesSnapshot.timestamp.desc())
        .limit(1)
    )
    if latest is None:
        return []
    snapshots = list(session.scalars(
        select(FuturesSnapshot)
        .where(
            FuturesSnapshot.symbol == symbol,
            FuturesSnapshot.instrument_key == latest.instrument_key,
            FuturesSnapshot.timestamp >= start,
            FuturesSnapshot.timestamp <= end,
        )
        .order_by(FuturesSnapshot.timestamp)
    ))
    from services.futures_analysis import classify_futures_build_up

    points: list[FuturesRollingPoint] = []
    for index, current in enumerate(snapshots):
        if not _sampled(current.timestamp, start, minutes):
            continue
        baseline = _find_baseline_by_time(snapshots, index, minutes, tolerance_minutes)
        if baseline is None:
            continue
        price_change = None if current.futures_ltp is None or baseline.futures_ltp is None else current.futures_ltp - baseline.futures_ltp
        delta_oi = None if current.futures_oi is None or baseline.futures_oi is None else current.futures_oi - baseline.futures_oi
        positioning = classify_futures_build_up(price_change, delta_oi)
        points.append(FuturesRollingPoint(
            timestamp=current.timestamp,
            expiry=current.expiry,
            lot_size=current.lot_size,
            baseline_timestamp=baseline.timestamp,
            current_oi=current.futures_oi,
            previous_oi=baseline.futures_oi,
            delta_oi=delta_oi,
            delta_oi_pct=_percent(delta_oi, baseline.futures_oi),
            current_price=current.futures_ltp,
            previous_price=baseline.futures_ltp,
            price_change=price_change,
            price_change_pct=_percent(price_change, baseline.futures_ltp),
            volume=current.futures_volume,
            classification=positioning.classification,
            classification_color=positioning.color,
        ))
    return points


def get_futures_daily_change_series(
    session: Session,
    symbol: str,
    trading_date: date,
    sampling_minutes: int = 5,
) -> list[FuturesDailyChangePoint]:
    """Use broker daily closing OI as the baseline, including for old snapshots."""
    if sampling_minutes <= 0:
        raise ValueError("sampling_minutes must be positive.")
    start = datetime.combine(trading_date, MARKET_OPEN, tzinfo=IST)
    end = datetime.combine(trading_date, MARKET_CLOSE, tzinfo=IST)
    latest = session.scalar(
        select(FuturesSnapshot)
        .where(FuturesSnapshot.symbol == symbol, FuturesSnapshot.timestamp >= start, FuturesSnapshot.timestamp <= end)
        .order_by(FuturesSnapshot.timestamp.desc())
        .limit(1)
    )
    if latest is None:
        return []
    previous = previous_daily_close(session, latest.instrument_key, trading_date)
    snapshots = list(session.scalars(
        select(FuturesSnapshot)
        .where(
            FuturesSnapshot.symbol == symbol,
            FuturesSnapshot.instrument_key == latest.instrument_key,
            FuturesSnapshot.timestamp >= start,
            FuturesSnapshot.timestamp <= end,
        )
        .order_by(FuturesSnapshot.timestamp)
    ))
    points: list[FuturesDailyChangePoint] = []
    for snapshot in snapshots:
        if not _sampled_daily(snapshot.timestamp, start, sampling_minutes):
            continue
        premium = None if snapshot.futures_ltp is None else snapshot.futures_ltp - snapshot.spot_price
        points.append(FuturesDailyChangePoint(
            timestamp=snapshot.timestamp.astimezone(IST),
            lot_size=snapshot.lot_size,
            data_source=snapshot.data_source,
            spot_price=snapshot.spot_price,
            spot_volume=snapshot.spot_volume,
            futures_price=snapshot.futures_ltp,
            futures_oi=snapshot.futures_oi,
            futures_daily_change_oi=(snapshot.futures_daily_change_oi if snapshot.data_source == "LIVE_V3" else snapshot.futures_oi - previous.oi
                                     if previous is not None and snapshot.futures_oi is not None else None),
            futures_volume=snapshot.futures_volume,
            futures_premium=premium,
            expiry=snapshot.expiry,
            previous_close_date=previous_trading_day(trading_date) if snapshot.data_source == "LIVE_V3" else previous.trading_date if previous else None,
            previous_close_oi=(snapshot.futures_oi - snapshot.futures_daily_change_oi
                               if snapshot.data_source == "LIVE_V3" and snapshot.futures_oi is not None and snapshot.futures_daily_change_oi is not None
                               else previous.oi if previous and snapshot.data_source != "LIVE_V3" else None),
            oi_baseline_source="UPSTOX_QUOTE_PREVIOUS_OI" if snapshot.data_source == "LIVE_V3" else previous.source if previous else None,
            instrument_key=snapshot.instrument_key,
        ))
    return points


def get_options_daily_change_series(
    session: Session,
    symbol: str,
    trading_date: date,
    expiry: date,
    strikes: list[int | float | Decimal],
    sampling_minutes: int = 5,
) -> dict[str, dict[Decimal, list[OptionDailyChangePoint]]]:
    """Return stored option daily Change OI values for CE and PE from one query."""
    if sampling_minutes <= 0:
        raise ValueError("sampling_minutes must be positive.")
    decimal_strikes = [Decimal(str(strike)) for strike in strikes]
    if not decimal_strikes:
        return {"CE": {}, "PE": {}}
    start = datetime.combine(trading_date, MARKET_OPEN, tzinfo=IST)
    end = datetime.combine(trading_date, MARKET_CLOSE, tzinfo=IST)
    rows = list(session.scalars(
        select(OptionSnapshot)
        .where(
            OptionSnapshot.symbol == symbol,
            OptionSnapshot.expiry == expiry,
            OptionSnapshot.strike_price.in_(decimal_strikes),
            OptionSnapshot.option_type.in_(["CE", "PE"]),
            OptionSnapshot.timestamp >= start,
            OptionSnapshot.timestamp <= end,
        )
        .order_by(OptionSnapshot.option_type, OptionSnapshot.strike_price, OptionSnapshot.timestamp)
    ))
    grouped: dict[tuple[str, Decimal], list[OptionSnapshot]] = {}
    for row in rows:
        grouped.setdefault((row.option_type, row.strike_price), []).append(row)

    output: dict[str, dict[Decimal, list[OptionDailyChangePoint]]] = {"CE": {}, "PE": {}}
    for side in ("CE", "PE"):
        for strike in decimal_strikes:
            snapshots = grouped.get((side, strike), [])
            previous_close = previous_daily_close(session, snapshots[-1].option_instrument_key, trading_date) if snapshots else None
            points: list[OptionDailyChangePoint] = []
            previous_ltp = None
            for snapshot in snapshots:
                price_change = None if snapshot.ltp is None or previous_ltp is None else snapshot.ltp - previous_ltp
                if _sampled_daily(snapshot.timestamp, start, sampling_minutes):
                    points.append(OptionDailyChangePoint(
                        timestamp=snapshot.timestamp.astimezone(IST),
                        expiry=snapshot.expiry,
                        lot_size=snapshot.lot_size,
                        strike_price=snapshot.strike_price,
                        option_type=snapshot.option_type,
                        oi=snapshot.oi,
                        daily_change_oi=(snapshot.daily_change_oi if snapshot.data_source == "LIVE_V3_CHAIN" else snapshot.oi - previous_close.oi if previous_close is not None and snapshot.oi is not None else snapshot.daily_change_oi if snapshot.data_source == "LIVE" else None),
                        ltp=snapshot.ltp,
                        previous_snapshot_ltp=previous_ltp,
                        price_change_since_previous_snapshot=price_change,
                        volume=snapshot.volume,
                        instrument_key=snapshot.option_instrument_key,
                        previous_close_date=previous_trading_day(trading_date) if snapshot.data_source == "LIVE_V3_CHAIN" else previous_close.trading_date if previous_close else None,
                        oi_baseline_source="UPSTOX_PREV_OI" if snapshot.data_source == "LIVE_V3_CHAIN" else previous_close.source if previous_close else "UPSTOX_PREV_OI" if snapshot.data_source == "LIVE" else None,
                    ))
                if snapshot.ltp is not None:
                    previous_ltp = snapshot.ltp
            output[side][strike] = points
    return output


def get_option_rolling_series(
    session: Session,
    symbol: str,
    trading_date: date,
    expiry: date,
    strikes: list[int | float | Decimal],
    option_type: str,
    minutes: int | None,
    *,
    tolerance_minutes: int = 6,
) -> dict[Decimal, list[OptionRollingPoint]]:
    """Return sampled rolling OI deltas for selected strikes from one query."""
    side = option_type.upper()
    if side not in {"CE", "PE"}:
        raise ValueError("option_type must be CE or PE.")
    if minutes is not None and minutes <= 0:
        raise ValueError("minutes must be positive or None for Since Open.")
    decimal_strikes = [Decimal(str(strike)) for strike in strikes]
    if not decimal_strikes:
        return {}
    start = datetime.combine(trading_date, MARKET_OPEN, tzinfo=IST)
    end = datetime.combine(trading_date, MARKET_CLOSE, tzinfo=IST)
    rows = list(session.scalars(
        select(OptionSnapshot)
        .where(
            OptionSnapshot.symbol == symbol,
            OptionSnapshot.expiry == expiry,
            OptionSnapshot.option_type == side,
            OptionSnapshot.strike_price.in_(decimal_strikes),
            OptionSnapshot.timestamp >= start,
            OptionSnapshot.timestamp <= end,
            OptionSnapshot.oi.is_not(None),
        )
        .order_by(OptionSnapshot.strike_price, OptionSnapshot.timestamp)
    ))
    by_strike: dict[Decimal, list[OptionSnapshot]] = {strike: [] for strike in decimal_strikes}
    for row in rows:
        by_strike.setdefault(row.strike_price, []).append(row)

    from services.positioning import classify_option_positioning

    series: dict[Decimal, list[OptionRollingPoint]] = {}
    for strike, snapshots in by_strike.items():
        points: list[OptionRollingPoint] = []
        for index, current in enumerate(snapshots):
            if not _sampled(current.timestamp, start, minutes):
                continue
            baseline = _find_baseline_by_time(snapshots, index, minutes, tolerance_minutes)
            if baseline is None or baseline.oi is None or current.oi is None:
                continue
            delta_oi = current.oi - baseline.oi
            price_change = None if current.ltp is None or baseline.ltp is None else current.ltp - baseline.ltp
            positioning = classify_option_positioning(price_change, delta_oi, side)
            points.append(OptionRollingPoint(
                timestamp=current.timestamp,
                expiry=current.expiry,
                lot_size=current.lot_size,
                baseline_timestamp=baseline.timestamp,
                strike_price=current.strike_price,
                option_type=side,
                current_oi=current.oi,
                previous_oi=baseline.oi,
                delta_oi=delta_oi,
                delta_oi_pct=_percent(delta_oi, baseline.oi),
                current_ltp=current.ltp,
                previous_ltp=baseline.ltp,
                price_change=price_change,
                price_change_pct=_percent(price_change, baseline.ltp),
                volume=current.volume,
                positioning=positioning.label,
                positioning_color=positioning.color,
            ))
        series[strike] = points
    return series
