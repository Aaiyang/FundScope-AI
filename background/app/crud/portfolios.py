from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Holding, Portfolio, Transaction


def list_user_portfolios(db: Session, user_id: str) -> list[Portfolio]:
    return list(
        db.scalars(
            select(Portfolio)
            .where(Portfolio.user_id == user_id)
            .order_by(Portfolio.created_at)
        )
    )


def list_portfolio_holdings(db: Session, portfolio_id: str, user_id: str) -> list[Holding]:
    return list(
        db.scalars(
            select(Holding)
            .where(Holding.portfolio_id == portfolio_id, Holding.user_id == user_id)
            .order_by(Holding.created_at)
        )
    )


def get_user_holding(db: Session, holding_id: str, user_id: str) -> Holding | None:
    return db.scalar(select(Holding).where(Holding.id == holding_id, Holding.user_id == user_id))


def get_user_transaction(db: Session, transaction_id: str, user_id: str) -> Transaction | None:
    return db.scalar(
        select(Transaction).where(Transaction.id == transaction_id, Transaction.user_id == user_id)
    )
