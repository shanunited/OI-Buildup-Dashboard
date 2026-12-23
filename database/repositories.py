from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from database.models import FuturesSnapshot, Instrument, OptionSnapshot


class SnapshotRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add_instrument(self, **values: object) -> Instrument:
        statement = insert(Instrument).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=[Instrument.instrument_key],
            set_={key: value for key, value in values.items() if key != "instrument_key"},
        )
        self.session.execute(statement)
        return self.session.scalar(
            select(Instrument).where(Instrument.instrument_key == values["instrument_key"])
        )

    def add_futures_snapshot(self, **values: object) -> FuturesSnapshot:
        statement = insert(FuturesSnapshot).values(**values).on_conflict_do_nothing(
            index_elements=[FuturesSnapshot.timestamp, FuturesSnapshot.instrument_key]
        )
        self.session.execute(statement)
        return self.session.scalar(
            select(FuturesSnapshot).where(
                FuturesSnapshot.timestamp == values["timestamp"],
                FuturesSnapshot.instrument_key == values["instrument_key"],
            )
        )

    def add_option_snapshot(self, **values: object) -> OptionSnapshot:
        statement = insert(OptionSnapshot).values(**values).on_conflict_do_nothing(
            index_elements=[OptionSnapshot.timestamp, OptionSnapshot.option_instrument_key]
        )
        self.session.execute(statement)
        return self.session.scalar(
            select(OptionSnapshot).where(
                OptionSnapshot.timestamp == values["timestamp"],
                OptionSnapshot.option_instrument_key == values["option_instrument_key"],
            )
        )

    def snapshots_at(self, symbol: str, timestamp: datetime) -> tuple[FuturesSnapshot, list[OptionSnapshot]]:
        future = self.session.execute(
            select(FuturesSnapshot).where(FuturesSnapshot.symbol == symbol, FuturesSnapshot.timestamp == timestamp)
        ).scalar_one()
        options = list(self.session.scalars(
            select(OptionSnapshot).where(OptionSnapshot.symbol == symbol, OptionSnapshot.timestamp == timestamp).order_by(OptionSnapshot.option_type)
        ))
        return future, options
