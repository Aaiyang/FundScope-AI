from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import distinct, select
from sqlalchemy.orm import Session

from ..cache import get_json, hashed_cache_key, set_json
from ..dependencies import get_current_user, get_db
from ..estimation import estimate_error_backtest, estimate_fund_today, estimate_portfolio_today
from ..market_service import (
    BENCHMARKS,
    PERIOD_DATA_LENGTH,
    get_benchmark_history,
    get_exchange_quote,
    sync_fund_data,
)
from ..models import Holding, User
from ..providers.eastmoney import MarketDataError, eastmoney_provider


router = APIRouter(prefix="/market", tags=["market"])


@router.get("/funds/search")
def search_market_funds(
    keyword: str = Query(min_length=1, max_length=80),
    limit: int = Query(default=20, ge=1, le=50),
    _: User = Depends(get_current_user),
):
    key = hashed_cache_key("market:fund-search", {"keyword": keyword, "limit": limit})
    cached = get_json(key)
    if cached is not None:
        return cached
    try:
        items = eastmoney_provider.search_catalog(keyword, limit)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    result = [
        {
            "fund_code": item.fund_code,
            "fund_name": item.fund_name,
            "fund_type": item.fund_type,
            "source": "eastmoney",
        }
        for item in items
    ]
    set_json(key, result, 86400)
    return result


@router.get("/funds/{fund_code}/quote")
def get_market_quote(
    fund_code: str,
    _: User = Depends(get_current_user),
):
    if not fund_code.isdigit() or len(fund_code) != 6:
        raise HTTPException(status_code=422, detail="基金代码必须为六位数字")
    try:
        return get_exchange_quote(fund_code)
    except MarketDataError as exc:
        return {
            "fund_code": fund_code,
            "available": False,
            "degraded": True,
            "notice": f"场内行情暂不可用，正式净值不受影响。{exc}",
        }


@router.get("/funds/{fund_code}/estimate")
def get_fund_estimate(
    fund_code: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if not fund_code.isdigit() or len(fund_code) != 6:
        raise HTTPException(status_code=422, detail="基金代码必须为六位数字")
    try:
        return estimate_fund_today(db, fund_code)
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/portfolios/{portfolio_id}/estimate")
def get_portfolio_estimate(
    portfolio_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return estimate_portfolio_today(db, portfolio_id, current_user.id)
    except MarketDataError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/estimates/backtest")
def get_estimate_backtest(
    fund_code: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if fund_code and (not fund_code.isdigit() or len(fund_code) != 6):
        raise HTTPException(status_code=422, detail="基金代码必须为六位数字")
    return estimate_error_backtest(db, fund_code=fund_code, limit=limit)


@router.post("/sync-held-funds")
def sync_held_funds(
    history_days: int = Query(default=1095, ge=30, le=5000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fund_codes = list(
        db.scalars(select(distinct(Holding.fund_code)).where(Holding.user_id == current_user.id))
    )
    synced = []
    failed = []
    for fund_code in fund_codes:
        try:
            synced.append(sync_fund_data(db, fund_code, history_days))
        except MarketDataError as exc:
            failed.append({"fund_code": fund_code, "error": str(exc)})
    return {
        "requested": len(fund_codes),
        "synced": synced,
        "failed": failed,
        "partial_success": bool(synced) and bool(failed),
    }


@router.get("/benchmarks")
def list_benchmarks(_: User = Depends(get_current_user)):
    return [{"code": code, "name": item["name"]} for code, item in BENCHMARKS.items()]


@router.get("/benchmarks/{benchmark_code}/history")
def benchmark_history(
    benchmark_code: str,
    period: str = Query(default="1y"),
    _: User = Depends(get_current_user),
):
    if period not in PERIOD_DATA_LENGTH:
        raise HTTPException(status_code=422, detail="时间区间必须为 1m/3m/6m/1y/3y")
    try:
        return get_benchmark_history(benchmark_code, period)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
