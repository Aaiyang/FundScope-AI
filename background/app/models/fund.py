from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from .common import new_id, utcnow


class Fund(Base):
    __tablename__ = "funds"

    fund_code: Mapped[str] = mapped_column(String(12), primary_key=True)
    fund_name: Mapped[str] = mapped_column(String(120), index=True)
    fund_type: Mapped[str] = mapped_column(String(50), default="混合型")
    fund_company: Mapped[str] = mapped_column(String(120), default="")
    manager_name: Mapped[str] = mapped_column(String(80), default="")
    establish_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(30), default="中风险")
    management_fee: Mapped[float] = mapped_column(Float, default=0)
    custodian_fee: Mapped[float] = mapped_column(Float, default=0)
    data_source: Mapped[str] = mapped_column(String(30), default="demo")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FundNav(Base):
    __tablename__ = "fund_navs"
    __table_args__ = (UniqueConstraint("fund_code", "nav_date", name="uq_fund_nav_date"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    fund_code: Mapped[str] = mapped_column(ForeignKey("funds.fund_code"), index=True)
    nav_date: Mapped[date] = mapped_column(Date, index=True)
    unit_nav: Mapped[float] = mapped_column(Float)
    accumulated_nav: Mapped[float] = mapped_column(Float)
    daily_return: Mapped[float] = mapped_column(Float, default=0)


class FundMarketProfile(Base):
    __tablename__ = "fund_market_profiles"

    fund_code: Mapped[str] = mapped_column(ForeignKey("funds.fund_code"), primary_key=True)
    total_asset: Mapped[float | None] = mapped_column(Float, nullable=True)
    scale_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    benchmark: Mapped[str] = mapped_column(Text, default="")
    index_code: Mapped[str] = mapped_column(String(20), default="")
    index_name: Mapped[str] = mapped_column(String(120), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
