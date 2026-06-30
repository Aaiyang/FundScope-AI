from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from .common import new_id, utcnow


class FundEstimateSnapshot(Base):
    __tablename__ = "fund_estimate_snapshots"
    __table_args__ = (
        UniqueConstraint("fund_code", "estimate_date", name="uq_fund_estimate_snapshot_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    fund_code: Mapped[str] = mapped_column(String(12), index=True)
    fund_name: Mapped[str] = mapped_column(String(120), default="")
    estimate_date: Mapped[date] = mapped_column(Date, index=True)
    estimated_return: Mapped[float] = mapped_column(Float, default=0)
    estimated_return_pct: Mapped[float] = mapped_column(Float, default=0)
    coverage_ratio: Mapped[float] = mapped_column(Float, default=0)
    confidence: Mapped[float] = mapped_column(Float, default=0)
    method: Mapped[str] = mapped_column(String(80), default="realtime_top_holding_weighted")
    latest_nav_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    quote_status: Mapped[str] = mapped_column(String(40), default="estimated")
    market_status: Mapped[str] = mapped_column(String(40), default="")
    components_json: Mapped[str] = mapped_column(Text, default="[]")
    notice: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PortfolioEstimateSnapshot(Base):
    __tablename__ = "portfolio_estimate_snapshots"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "estimate_date", name="uq_portfolio_estimate_snapshot_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    portfolio_id: Mapped[str] = mapped_column(String(36), index=True)
    portfolio_name: Mapped[str] = mapped_column(String(120), default="")
    estimate_date: Mapped[date] = mapped_column(Date, index=True)
    estimate_status: Mapped[str] = mapped_column(String(40), default="")
    estimated_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_return: Mapped[float | None] = mapped_column(Float, nullable=True)
    available_count: Mapped[int] = mapped_column(Integer, default=0)
    holding_count: Mapped[int] = mapped_column(Integer, default=0)
    method: Mapped[str] = mapped_column(String(80), default="scheduled_portfolio_estimate")
    summary_json: Mapped[str] = mapped_column(Text, default="{}")
    notice: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
