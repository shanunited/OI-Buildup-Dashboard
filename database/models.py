from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, Index, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


IST = ZoneInfo("Asia/Kolkata")


class SnapshotDateTime(TypeDecorator[datetime]):
    """Store IST market clock times and restore their timezone on read."""

    impl = DateTime(timezone=False)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: object) -> datetime | None:
        if value is None or value.tzinfo is None:
            return value
        return value.astimezone(IST).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: object) -> datetime | None:
        if value is None or value.tzinfo is not None:
            return value
        return value.replace(tzinfo=IST)


class Base(DeclarativeBase):
    pass


class DailyClosingOI(Base):
    __tablename__ = "daily_closing_oi"

    instrument_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    trading_date: Mapped[date] = mapped_column(Date, primary_key=True)
    oi: Mapped[int] = mapped_column(BigInteger, nullable=False)
    close_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    volume: Mapped[int | None] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(String(30), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Instrument(Base):
    __tablename__ = "instruments"
    __table_args__ = (Index("ix_instruments_symbol", "symbol"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    instrument_key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False)
    instrument_type: Mapped[str] = mapped_column(String(30), nullable=False)
    lot_size: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class FuturesSnapshot(Base):
    __tablename__ = "futures_snapshots"
    __table_args__ = (
        UniqueConstraint("timestamp", "instrument_key", name="uq_futures_snapshot_time_instrument"),
        Index("ix_futures_symbol_timestamp", "symbol", "timestamp"),
        Index("ix_futures_symbol_expiry_timestamp", "symbol", "expiry", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(SnapshotDateTime(), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    instrument_key: Mapped[str] = mapped_column(String(100), nullable=False)
    expiry: Mapped[date] = mapped_column(Date, nullable=False)
    lot_size: Mapped[int | None] = mapped_column(Integer)
    spot_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    spot_volume: Mapped[int | None] = mapped_column(BigInteger)
    futures_ltp: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    futures_oi: Mapped[int | None] = mapped_column(BigInteger)
    futures_daily_change_oi: Mapped[int | None] = mapped_column(BigInteger)
    futures_volume: Mapped[int | None] = mapped_column(BigInteger)
    data_source: Mapped[str] = mapped_column(String(20), server_default="LIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class OptionSnapshot(Base):
    __tablename__ = "option_snapshots"
    __table_args__ = (
        CheckConstraint("option_type IN ('CE', 'PE')", name="ck_option_snapshot_type"),
        UniqueConstraint("timestamp", "option_instrument_key", name="uq_option_snapshot_time_instrument"),
        Index("ix_options_symbol_timestamp", "symbol", "timestamp"),
        Index("ix_options_contract_timestamp", "symbol", "expiry", "strike_price", "option_type", "timestamp"),
        Index("ix_options_instrument_timestamp", "option_instrument_key", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(SnapshotDateTime(), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    underlying_instrument_key: Mapped[str] = mapped_column(String(100), nullable=False)
    expiry: Mapped[date] = mapped_column(Date, nullable=False)
    strike_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    option_type: Mapped[str] = mapped_column(String(2), nullable=False)
    option_instrument_key: Mapped[str] = mapped_column(String(100), nullable=False)
    lot_size: Mapped[int | None] = mapped_column(Integer)
    ltp: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    oi: Mapped[int | None] = mapped_column(BigInteger)
    daily_change_oi: Mapped[int | None] = mapped_column(BigInteger)
    volume: Mapped[int | None] = mapped_column(BigInteger)
    data_source: Mapped[str] = mapped_column(String(20), server_default="LIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
