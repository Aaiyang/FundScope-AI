from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..cache import cache_key, get_json, invalidate_portfolio, set_json
from ..crud import portfolios as portfolio_crud
from ..dependencies import get_current_user, get_db
from ..models import Holding, User
from ..schemas import HoldingCreate, HoldingUpdate
from ..services import (
    add_manual_adjustment,
    ensure_fund,
    ensure_portfolio_owner,
    holding_to_dict,
)


router = APIRouter(tags=["holdings"])


@router.get("/portfolios/{portfolio_id}/holdings")
def list_holdings(
    portfolio_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    key = cache_key("portfolio", "holdings", current_user.id, portfolio_id)
    cached = get_json(key)
    if cached is not None:
        return cached
    ensure_portfolio_owner(db, portfolio_id, current_user.id)
    holdings = portfolio_crud.list_portfolio_holdings(db, portfolio_id, current_user.id)
    total = sum(holding_to_dict(db, item)["market_value"] for item in holdings)
    result = [holding_to_dict(db, item, total) for item in holdings]
    set_json(key, result, 600)
    return result


@router.post("/portfolios/{portfolio_id}/holdings", status_code=status.HTTP_201_CREATED)
def create_holding(
    portfolio_id: str,
    payload: HoldingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ensure_portfolio_owner(db, portfolio_id, current_user.id)
    ensure_fund(db, payload.fund_code)
    holding = Holding(
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        fund_code=payload.fund_code,
        shares=payload.shares,
        cost_amount=payload.cost_amount,
        average_cost=payload.cost_amount / payload.shares,
        account_type=payload.account_type,
        notes=payload.notes,
    )
    db.add(holding)
    add_manual_adjustment(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        fund_code=payload.fund_code,
        shares=payload.shares,
        cost_amount=payload.cost_amount,
        notes="由持仓录入创建",
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该组合已存在此基金持仓") from exc
    db.refresh(holding)
    invalidate_portfolio(current_user.id, portfolio_id)
    return holding_to_dict(db, holding)


@router.put("/holdings/{holding_id}")
def update_holding(
    holding_id: str,
    payload: HoldingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    holding = portfolio_crud.get_user_holding(db, holding_id, current_user.id)
    if not holding:
        raise HTTPException(status_code=404, detail="持仓不存在")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(holding, field, value)
    holding.average_cost = holding.cost_amount / holding.shares
    add_manual_adjustment(
        db,
        user_id=current_user.id,
        portfolio_id=holding.portfolio_id,
        fund_code=holding.fund_code,
        shares=holding.shares,
        cost_amount=holding.cost_amount,
        notes="由持仓修改创建",
    )
    db.commit()
    db.refresh(holding)
    invalidate_portfolio(current_user.id, holding.portfolio_id)
    return holding_to_dict(db, holding)


@router.delete("/holdings/{holding_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_holding(
    holding_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    holding = portfolio_crud.get_user_holding(db, holding_id, current_user.id)
    if not holding:
        raise HTTPException(status_code=404, detail="持仓不存在")
    add_manual_adjustment(
        db,
        user_id=current_user.id,
        portfolio_id=holding.portfolio_id,
        fund_code=holding.fund_code,
        shares=0,
        cost_amount=0,
        notes="由删除持仓创建",
    )
    portfolio_id = holding.portfolio_id
    db.delete(holding)
    db.commit()
    invalidate_portfolio(current_user.id, portfolio_id)
