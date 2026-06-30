from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..dependencies import get_current_user, get_db
from ..market_news_service import daily_finance_summary, holding_related_news, news_impact_analysis
from ..models import User
from ..providers.eastmoney import MarketDataError


router = APIRouter(prefix="/news", tags=["news"])


@router.get("/holding-related")
def get_holding_related_news(
    portfolio_id: str | None = None,
    limit_per_holding: int = Query(default=4, ge=1, le=10),
    time_range: str | None = Query(default=None),
    strict_time: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return holding_related_news(
            db,
            current_user.id,
            portfolio_id=portfolio_id,
            limit_per_holding=limit_per_holding,
            time_range=time_range,
            strict_time=strict_time,
        )
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/daily-summary")
def get_daily_finance_summary(
    limit_per_keyword: int = Query(default=3, ge=1, le=8),
    time_range: str | None = Query(default="today"),
    strict_time: bool = Query(default=True),
    _: User = Depends(get_current_user),
):
    try:
        return daily_finance_summary(
            limit_per_keyword=limit_per_keyword,
            time_range=time_range,
            strict_time=strict_time,
        )
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/impact-analysis")
def get_news_impact_analysis(
    portfolio_id: str | None = None,
    limit_per_holding: int = Query(default=4, ge=1, le=10),
    time_range: str | None = Query(default=None),
    strict_time: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return news_impact_analysis(
            db,
            current_user.id,
            portfolio_id=portfolio_id,
            limit_per_holding=limit_per_holding,
            time_range=time_range,
            strict_time=strict_time,
        )
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
