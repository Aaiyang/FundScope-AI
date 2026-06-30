from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..cache import cache_key, get_json, set_json
from ..crud import portfolios as portfolio_crud
from ..dependencies import get_current_user, get_db
from ..models import User
from ..services import get_portfolio_summary


router = APIRouter(prefix="/portfolios", tags=["portfolios"])


@router.get("")
def list_portfolios(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return [
        {
            "id": item.id,
            "name": item.name,
            "description": item.description,
            "created_at": item.created_at,
        }
        for item in portfolio_crud.list_user_portfolios(db, current_user.id)
    ]


@router.get("/{portfolio_id}/summary")
def portfolio_summary(
    portfolio_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    key = cache_key("portfolio", "summary", current_user.id, portfolio_id)
    cached = get_json(key)
    if cached is not None:
        return cached
    result = get_portfolio_summary(db, portfolio_id, current_user.id)
    set_json(key, result, 30)
    return result
