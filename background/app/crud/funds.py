from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Fund, FundNav


def list_funds(db: Session, keyword: str = "") -> list[Fund]:
    statement = select(Fund).order_by(Fund.fund_code)
    if keyword:
        statement = statement.where(
            (Fund.fund_code.contains(keyword)) | (Fund.fund_name.contains(keyword))
        )
    return list(db.scalars(statement))


def list_navs(
    db: Session,
    fund_code: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[FundNav]:
    statement = select(FundNav).where(FundNav.fund_code == fund_code)
    if start_date:
        statement = statement.where(FundNav.nav_date >= start_date)
    if end_date:
        statement = statement.where(FundNav.nav_date <= end_date)
    return list(db.scalars(statement.order_by(FundNav.nav_date)))


def latest_nav(db: Session, fund_code: str) -> FundNav | None:
    return db.scalar(
        select(FundNav)
        .where(FundNav.fund_code == fund_code)
        .order_by(FundNav.nav_date.desc())
        .limit(1)
    )
