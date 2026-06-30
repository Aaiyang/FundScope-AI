from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..cache import cache_key, get_json, set_json
from ..crud import funds as fund_crud
from ..dependencies import get_current_user, get_db
from ..market_service import get_fund_metrics, sync_fund_data
from ..models import User
from ..providers.eastmoney import MarketDataError
from ..services import build_fund_report, ensure_fund, fund_detail


router = APIRouter(prefix="/funds", tags=["funds"])


@router.get("")
def list_funds(
    keyword: str = "",
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    key = cache_key("fund", "list", keyword or "all")
    cached = get_json(key)
    if cached is not None:
        return cached
    result = [fund_detail(db, item.fund_code) for item in fund_crud.list_funds(db, keyword)]
    set_json(key, result, 86400)
    return result


@router.post("/{fund_code}/sync")
def sync_fund(
    fund_code: str,
    history_days: int = Query(default=365, ge=30, le=5000),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if not fund_code.isdigit() or len(fund_code) != 6:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="基金代码必须为六位数字")
    try:
        return sync_fund_data(db, fund_code, history_days)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/{fund_code}")
def get_fund(
    fund_code: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    key = cache_key("fund", "info", fund_code)
    cached = get_json(key)
    if cached is not None:
        return cached
    result = fund_detail(db, fund_code)
    set_json(key, result, 86400)
    return result


@router.get("/{fund_code}/navs")
def get_fund_navs(
    fund_code: str,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    key = cache_key("fund", "navs", fund_code, start_date or "all", end_date or "all")
    cached = get_json(key)
    if cached is not None:
        return cached
    ensure_fund(db, fund_code)
    result = [
        {
            "nav_date": item.nav_date.isoformat(),
            "unit_nav": item.unit_nav,
            "accumulated_nav": item.accumulated_nav,
            "daily_return": item.daily_return,
        }
        for item in fund_crud.list_navs(db, fund_code, start_date, end_date)
    ]
    set_json(key, result, 21600)
    return result


@router.get("/{fund_code}/report")
def get_fund_report(
    fund_code: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    key = cache_key("fund", "report", fund_code)
    cached = get_json(key)
    if cached is not None:
        return cached
    result = build_fund_report(db, fund_code)
    set_json(key, result, 3600)
    return result


@router.get("/{fund_code}/metrics")
def fund_metrics(
    fund_code: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    ensure_fund(db, fund_code)
    return get_fund_metrics(db, fund_code)
