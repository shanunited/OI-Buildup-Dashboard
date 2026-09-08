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
        ).returning(Instrument)
        return self.session.execute(statement).scalar_one()

    def add_futures_snapshot(self, **values: object) -> FuturesSnapshot:
        statement = insert(FuturesSnapshot).values(**values).on_conflict_do_nothing(
            constraint="uq_futures_snapshot_time_instrument"
        ).returning(FuturesSnapshot)
        snapshot = self.session.execute(statement).scalar_one_or_none()
        if snapshot is not None:
            return snapshot
        return self.session.execute(
            select(FuturesSnapshot).where(
                FuturesSnapshot.timestamp == values["timestamp"],
                FuturesSnapshot.instrument_key == values["instrument_key"],
            )
        ).scalar_one()

    def add_option_snapshot(self, **values: object) -> OptionSnapshot:
        statement = insert(OptionSnapshot).values(**values).on_conflict_do_nothing(
            constraint="uq_option_snapshot_time_instrument"
        ).returning(OptionSnapshot)
        snapshot = self.session.execute(statement).scalar_one_or_none()
        if snapshot is not None:
            return snapshot
        return self.session.execute(
            select(OptionSnapshot).where(
                OptionSnapshot.timestamp == values["timestamp"],
                OptionSnapshot.option_instrument_key == values["option_instrument_key"],
            )
        ).scalar_one()

    def snapshots_at(self, symbol: str, timestamp: datetime) -> tuple[FuturesSnapshot, list[OptionSnapshot]]:
        future = self.session.execute(
            select(FuturesSnapshot).where(FuturesSnapshot.symbol == symbol, FuturesSnapshot.timestamp == timestamp)
        ).scalar_one()
        options = list(self.session.scalars(
            select(OptionSnapshot).where(OptionSnapshot.symbol == symbol, OptionSnapshot.timestamp == timestamp).order_by(OptionSnapshot.option_type)
        ))
        return future, options
