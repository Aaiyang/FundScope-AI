from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..dependencies import get_current_user, get_db
from ..models import User
from ..scheduler import (
    JOB_ESTIMATE_DAILY,
    JOB_MAJOR_ANNOUNCEMENT_SCAN,
    JOB_NAV_UPDATE,
    JOB_NEWS_SUMMARY,
    background_scheduler,
    recent_job_runs,
    run_daily_finance_news_summary_job,
    run_daily_official_nav_update_job,
    run_daily_portfolio_estimate_job,
    run_major_announcement_scan_job,
)


router = APIRouter(prefix="/scheduler", tags=["scheduler"])


@router.get("/status")
def scheduler_status(_: User = Depends(get_current_user)):
    return background_scheduler.status()


@router.get("/runs")
def scheduler_runs(
    job_name: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return recent_job_runs(db, job_name=job_name, limit=limit)


@router.post("/jobs/{job_name}/run")
def run_scheduler_job_now(
    job_name: str,
    _: User = Depends(get_current_user),
):
    if job_name == JOB_ESTIMATE_DAILY:
        return run_daily_portfolio_estimate_job()
    if job_name == JOB_NAV_UPDATE:
        return run_daily_official_nav_update_job()
    if job_name == JOB_NEWS_SUMMARY:
        return run_daily_finance_news_summary_job()
    if job_name == JOB_MAJOR_ANNOUNCEMENT_SCAN:
        return run_major_announcement_scan_job()
    raise HTTPException(
        status_code=404,
        detail=f"未知任务：{job_name}。可选：{JOB_ESTIMATE_DAILY}/{JOB_NAV_UPDATE}/{JOB_NEWS_SUMMARY}/{JOB_MAJOR_ANNOUNCEMENT_SCAN}",
    )
