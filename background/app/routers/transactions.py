from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..cache import invalidate_portfolio
from ..crud import portfolios as portfolio_crud
from ..dependencies import get_current_user, get_db
from ..models import Holding, Transaction, User
from ..schemas import TransactionCreate, TransactionUpdate
from ..services import ensure_fund, ensure_portfolio_owner, recalculate_holding


router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("")
def list_transactions(
    portfolio_id: str,
    fund_code: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ensure_portfolio_owner(db, portfolio_id, current_user.id)
    statement = select(Transaction).where(
        Transaction.portfolio_id == portfolio_id,
        Transaction.user_id == current_user.id,
    )
    if fund_code:
        statement = statement.where(Transaction.fund_code == fund_code)
    items = db.scalars(statement.order_by(Transaction.transaction_date.desc(), Transaction.created_at.desc()))
    return [
        {
            "id": item.id,
            "portfolio_id": item.portfolio_id,
            "fund_code": item.fund_code,
            "transaction_type": item.transaction_type,
            "transaction_date": item.transaction_date,
            "amount": item.amount,
            "shares": item.shares,
            "nav": item.nav,
            "fee": item.fee,
            "notes": item.notes,
        }
        for item in items
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ensure_portfolio_owner(db, payload.portfolio_id, current_user.id)
    ensure_fund(db, payload.fund_code)
    if payload.transaction_type not in {"buy", "sell", "dividend", "manual_adjust"}:
        raise HTTPException(status_code=422, detail="暂支持 buy/sell/dividend/manual_adjust")
    if payload.transaction_type == "buy" and payload.shares <= 0:
        raise HTTPException(status_code=422, detail="买入份额必须大于 0")
    if payload.transaction_type == "sell":
        holding = db.scalar(
            select(Holding).where(
                Holding.portfolio_id == payload.portfolio_id,
                Holding.user_id == current_user.id,
                Holding.fund_code == payload.fund_code,
            )
        )
        if payload.shares <= 0:
            raise HTTPException(status_code=422, detail="卖出份额必须大于 0")
        if not holding or payload.shares > holding.shares:
            raise HTTPException(status_code=422, detail="卖出份额超过当前持仓")
    transaction = Transaction(user_id=current_user.id, **payload.model_dump())
    db.add(transaction)
    db.flush()
    recalculate_holding(db, payload.portfolio_id, current_user.id, payload.fund_code)
    db.commit()
    db.refresh(transaction)
    invalidate_portfolio(current_user.id, payload.portfolio_id)
    return {"id": transaction.id, **payload.model_dump()}


@router.put("/{transaction_id}")
def update_transaction(
    transaction_id: str,
    payload: TransactionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    transaction = portfolio_crud.get_user_transaction(db, transaction_id, current_user.id)
    if not transaction:
        raise HTTPException(status_code=404, detail="交易记录不存在")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(transaction, field, value)
    db.flush()
    recalculate_holding(db, transaction.portfolio_id, current_user.id, transaction.fund_code)
    db.commit()
    invalidate_portfolio(current_user.id, transaction.portfolio_id)
    return {"id": transaction.id, "status": "updated"}


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    transaction = portfolio_crud.get_user_transaction(db, transaction_id, current_user.id)
    if not transaction:
        raise HTTPException(status_code=404, detail="交易记录不存在")
    portfolio_id, fund_code = transaction.portfolio_id, transaction.fund_code
    db.delete(transaction)
    db.flush()
    recalculate_holding(db, portfolio_id, current_user.id, fund_code)
    db.commit()
    invalidate_portfolio(current_user.id, portfolio_id)
