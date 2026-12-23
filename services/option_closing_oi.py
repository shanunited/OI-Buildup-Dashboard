"""Date-specific closing option OI from the broker's bulk OI endpoint."""
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select, func

from api.upstox_client import UpstoxError
from database.models import DailyClosingOI, OptionSnapshot, Instrument
from services.closing_oi import whole_quantity, store_closing_records, closing_state, latest_publishable_day
from services.market_calendar import trading_day_info, previous_trading_day

LOG = logging.getLogger("collector.option_closing_oi")


def refresh_option_closes(session, client, underlying_key: str, expiry: date, day: date, contracts: list[dict]) -> int:
    # The bulk endpoint carries the previous session forward on holidays.
    # Never store that response under the requested holiday's date.
    if not trading_day_info(day)["is_trading_day"] or day > latest_publishable_day():
        return 0
    data = client._get("/v2/market/oi", dict(instrument_key=underlying_key, expiry=expiry.isoformat(), date=day.isoformat()))
    if not isinstance(data, dict) or not isinstance(data.get("call_put_oi_data_list"), list):
        raise UpstoxError("The broker daily option OI response was malformed.")
    returned_expiry = str(data.get("expiry", ""))
    try:
        parsed_expiry = date.fromisoformat(returned_expiry)
    except ValueError:
        try:
            parsed_expiry = datetime.strptime(returned_expiry, "%d-%m-%Y").date()
        except ValueError as exc:
            raise UpstoxError("The broker daily option OI expiry was missing or invalid.") from exc
    if parsed_expiry != expiry:
        raise UpstoxError("The broker daily option OI expiry did not match the requested contract.")
    by_strike = {Decimal(str(row["strike_price"])): row for row in data["call_put_oi_data_list"] if row.get("strike_price") is not None}
    records = {}
    for contract in contracts:
        row = by_strike.get(Decimal(str(contract["strike_price"])), {})
        quantity = whole_quantity(row.get("call_oi" if contract["option_type"] == "CE" else "put_oi"))
        if quantity is None:
            continue
        key = contract["instrument_key"]
        records[key] = dict(instrument_key=key, trading_date=day, oi=quantity,
                            close_price=None, volume=None, source="UPSTOX_OPTION_DAILY")
    return store_closing_records(session, list(records.values()))


def ensure_option_closes(session, client, underlying_key: str, expiry: date, day: date, contracts: list[dict]) -> None:
    keys = {row["instrument_key"] for row in contracts}
    if not keys:
        return
    for candidate in (previous_trading_day(day), day):
        if candidate > latest_publishable_day() or not trading_day_info(candidate)["is_trading_day"]:
            continue
        existing = set(session.scalars(select(DailyClosingOI.instrument_key).where(
            DailyClosingOI.instrument_key.in_(keys), DailyClosingOI.trading_date == candidate,
        )))
        if existing == keys:
            continue
        try:
            refresh_option_closes(session, client, underlying_key, expiry, candidate, contracts)
        except UpstoxError as exc:
            LOG.warning("Daily option OI unavailable: underlying=%s expiry=%s day=%s: %s", underlying_key, expiry, candidate, exc)


def option_metadata(session, symbol: str, expiry: date, strikes: list) -> list[dict]:
    if not strikes:
        return []
    rows = session.execute(select(
        OptionSnapshot.option_instrument_key, OptionSnapshot.strike_price, OptionSnapshot.option_type,
        OptionSnapshot.underlying_instrument_key, func.max(func.coalesce(OptionSnapshot.lot_size, Instrument.lot_size)),
    ).outerjoin(Instrument, Instrument.instrument_key == OptionSnapshot.option_instrument_key)
      .where(OptionSnapshot.symbol == symbol, OptionSnapshot.expiry == expiry,
            OptionSnapshot.strike_price.in_([Decimal(str(value)) for value in strikes]))
      .group_by(OptionSnapshot.option_instrument_key, OptionSnapshot.strike_price,
                OptionSnapshot.option_type, OptionSnapshot.underlying_instrument_key)).all()
    return [dict(instrument_key=key, strike_price=strike, option_type=side, underlying_key=underlying,
                 lot_size=size) for key, strike, side, underlying, size in rows]


def option_closing_states(session, contracts: list[dict], day: date) -> dict:
    output = {"CE": {}, "PE": {}}
    for contract in contracts:
        state = closing_state(session, contract["instrument_key"], day, contract.get("lot_size"))
        strike = format(Decimal(str(contract["strike_price"])).normalize(), "f")
        output[contract["option_type"]][strike] = {**state, "strike_price": contract["strike_price"], "option_type": contract["option_type"]}
    return output
