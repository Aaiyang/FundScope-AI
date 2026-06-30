from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .database import SessionLocal
from .estimation import estimate_portfolio_today
from .market_news_service import daily_finance_summary
from .market_service import sync_fund_data
from .models import (
    Fund,
    Holding,
    Portfolio,
    PortfolioEstimateSnapshot,
    ScheduledJobRun,
    User,
    UserNotification,
    WatchlistItem,
)
from .models.common import utcnow
from .providers.eastmoney import MarketDataError, eastmoney_provider


CN_TZ = ZoneInfo("Asia/Shanghai")

JOB_ESTIMATE_DAILY = "daily_portfolio_estimate"
JOB_NAV_UPDATE = "daily_official_nav_update"
JOB_NEWS_SUMMARY = "daily_finance_news_summary"
JOB_MAJOR_ANNOUNCEMENT_SCAN = "major_announcement_scan"

MAJOR_ANNOUNCEMENT_KEYWORDS = [
    "重大",
    "基金经理变更",
    "变更基金经理",
    "暂停申购",
    "暂停赎回",
    "恢复申购",
    "恢复赎回",
    "限制申购",
    "限购",
    "分红",
    "清算",
    "终止",
    "转型",
    "持有人大会",
    "基金合同",
    "招募说明书",
    "投资范围",
    "份额折算",
    "异常波动",
]


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _json_loads(value: str | None) -> Any:
    if not value:
        return {}
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return {}


def _parse_hhmm(value: str, fallback: str) -> time:
    raw = (value or fallback).strip()
    try:
        hour, minute = raw.split(":", 1)
        return time(int(hour), int(minute), tzinfo=CN_TZ)
    except Exception:
        hour, minute = fallback.split(":", 1)
        return time(int(hour), int(minute), tzinfo=CN_TZ)


def _scheduled_datetime(day: date, hhmm: str, fallback: str) -> datetime:
    scheduled_time = _parse_hhmm(hhmm, fallback)
    return datetime.combine(day, scheduled_time).astimezone(CN_TZ)


def _job_dedupe_key(job_name: str, run_date: date) -> str:
    return f"{job_name}:{run_date.isoformat()}"


def _job_exists(db: Session, dedupe_key: str) -> bool:
    return db.scalar(select(ScheduledJobRun.id).where(ScheduledJobRun.dedupe_key == dedupe_key).limit(1)) is not None


def _start_job(db: Session, job_name: str, dedupe_key: str, run_date: date, scheduled_for: datetime | None) -> ScheduledJobRun | None:
    if _job_exists(db, dedupe_key):
        return None
    run = ScheduledJobRun(
        job_name=job_name,
        dedupe_key=dedupe_key,
        run_date=run_date,
        scheduled_for=scheduled_for,
        status="running",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _finish_job(db: Session, run: ScheduledJobRun, *, status: str, summary: dict[str, Any], error: str = "") -> None:
    run.status = status
    run.summary_json = _json_dumps(summary)
    run.error_message = error
    run.finished_at = utcnow()
    db.commit()


def _create_notification(
    db: Session,
    *,
    user_id: str,
    notification_type: str,
    severity: str,
    title: str,
    content: str,
    dedupe_key: str,
    related_fund_code: str = "",
    related_fund_name: str = "",
    related_url: str = "",
    source: str = "",
    metadata: dict[str, Any] | None = None,
) -> bool:
    exists = db.scalar(select(UserNotification.id).where(UserNotification.dedupe_key == dedupe_key).limit(1))
    if exists:
        return False
    db.add(
        UserNotification(
            user_id=user_id,
            notification_type=notification_type,
            severity=severity,
            title=title[:220],
            content=content,
            related_fund_code=related_fund_code,
            related_fund_name=related_fund_name,
            related_url=related_url,
            source=source,
            dedupe_key=dedupe_key,
            metadata_json=_json_dumps(metadata or {}),
        )
    )
    db.commit()
    return True


def _held_and_watched_fund_codes(db: Session) -> list[str]:
    codes = set(db.scalars(select(Holding.fund_code).distinct()))
    codes.update(db.scalars(select(WatchlistItem.fund_code).distinct()))
    return sorted(code for code in codes if code)


def _safe_iso_date(value: Any, fallback: date) -> date:
    if isinstance(value, date):
        return value
    if not value:
        return fallback
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return fallback


def _portfolio_snapshot_method(result: dict[str, Any]) -> str:
    items = result.get("items") or []
    statuses = {item.get("estimate_status") for item in items if isinstance(item, dict)}
    methods = {item.get("method") for item in items if isinstance(item, dict)}
    if statuses and statuses <= {"actual_nav_available"}:
        return "official_nav"
    if "after_close_top_holding_weighted" in methods:
        return "after_close_top_holding_weighted"
    return "scheduled_portfolio_estimate"


def _record_portfolio_estimate_snapshot(
    db: Session,
    portfolio: Portfolio,
    result: dict[str, Any],
    *,
    run_date: date,
) -> None:
    estimate_date = _safe_iso_date(result.get("estimate_date"), run_date)
    current = db.scalar(
        select(PortfolioEstimateSnapshot)
        .where(
            PortfolioEstimateSnapshot.portfolio_id == portfolio.id,
            PortfolioEstimateSnapshot.estimate_date == estimate_date,
        )
        .limit(1)
    )
    if current is None:
        current = PortfolioEstimateSnapshot(
            user_id=portfolio.user_id,
            portfolio_id=portfolio.id,
            estimate_date=estimate_date,
        )
        db.add(current)
    current.user_id = portfolio.user_id
    current.portfolio_name = portfolio.name
    current.estimate_status = result.get("estimate_status") or ""
    current.estimated_profit = result.get("estimated_profit")
    current.estimated_return = result.get("estimated_return")
    current.available_count = int(result.get("available_count") or 0)
    current.holding_count = int(result.get("holding_count") or 0)
    current.method = _portfolio_snapshot_method(result)
    current.summary_json = _json_dumps(result)
    current.notice = result.get("notice") or ""
    db.commit()


def run_daily_portfolio_estimate_job(*, run_date: date | None = None, scheduled_for: datetime | None = None) -> dict[str, Any]:
    run_date = run_date or datetime.now(CN_TZ).date()
    with SessionLocal() as db:
        run = _start_job(
            db,
            JOB_ESTIMATE_DAILY,
            _job_dedupe_key(JOB_ESTIMATE_DAILY, run_date),
            run_date,
            scheduled_for,
        )
        if run is None:
            return {"job": JOB_ESTIMATE_DAILY, "status": "skipped", "reason": "今日任务已经执行或已记录"}
        try:
            portfolios = list(db.scalars(select(Portfolio).order_by(Portfolio.created_at)))
            items = []
            failed = []
            for portfolio in portfolios:
                try:
                    result = estimate_portfolio_today(
                        db,
                        portfolio.id,
                        portfolio.user_id,
                        allow_after_close_snapshot=True,
                    )
                    _record_portfolio_estimate_snapshot(db, portfolio, result, run_date=run_date)
                    items.append(
                        {
                            "portfolio_id": portfolio.id,
                            "portfolio_name": portfolio.name,
                            "user_id": portfolio.user_id,
                            "estimate_status": result.get("estimate_status"),
                            "estimate_date": result.get("estimate_date"),
                            "estimated_profit": result.get("estimated_profit"),
                            "estimated_return": result.get("estimated_return"),
                            "available_count": result.get("available_count"),
                            "holding_count": result.get("holding_count"),
                            "notice": result.get("notice"),
                        }
                    )
                except Exception as exc:
                    failed.append({"portfolio_id": portfolio.id, "user_id": portfolio.user_id, "error": str(exc)})
            status = "success" if not failed else ("partial" if items else "failed")
            summary = {
                "run_date": run_date.isoformat(),
                "portfolio_count": len(portfolios),
                "estimated_count": len(items),
                "failed_count": len(failed),
                "items": items,
                "failed": failed,
                "notice": "15:30 盘后估算只在取得当日个股行情时生成；不会使用旧行情替代。",
            }
            _finish_job(db, run, status=status, summary=summary, error="；".join(item["error"] for item in failed[:3]))
            return {"job": JOB_ESTIMATE_DAILY, "status": status, "summary": summary}
        except Exception as exc:
            summary = {"run_date": run_date.isoformat(), "failed": True}
            _finish_job(db, run, status="failed", summary=summary, error=str(exc))
            return {"job": JOB_ESTIMATE_DAILY, "status": "failed", "error": str(exc)}


def run_daily_official_nav_update_job(*, run_date: date | None = None, scheduled_for: datetime | None = None) -> dict[str, Any]:
    run_date = run_date or datetime.now(CN_TZ).date()
    with SessionLocal() as db:
        run = _start_job(
            db,
            JOB_NAV_UPDATE,
            _job_dedupe_key(JOB_NAV_UPDATE, run_date),
            run_date,
            scheduled_for,
        )
        if run is None:
            return {"job": JOB_NAV_UPDATE, "status": "skipped", "reason": "今日任务已经执行或已记录"}
        try:
            fund_codes = _held_and_watched_fund_codes(db)
            synced = []
            failed = []
            for fund_code in fund_codes:
                try:
                    synced.append(sync_fund_data(db, fund_code, history_days=45))
                except MarketDataError as exc:
                    failed.append({"fund_code": fund_code, "error": str(exc)})
                except Exception as exc:
                    failed.append({"fund_code": fund_code, "error": str(exc)})

            portfolios = list(db.scalars(select(Portfolio).order_by(Portfolio.created_at)))
            actual_results = []
            for portfolio in portfolios:
                try:
                    result = estimate_portfolio_today(db, portfolio.id, portfolio.user_id)
                    _record_portfolio_estimate_snapshot(db, portfolio, result, run_date=run_date)
                    actual_results.append({"portfolio_id": portfolio.id, "user_id": portfolio.user_id, **result})
                except Exception as exc:
                    failed.append({"portfolio_id": portfolio.id, "error": str(exc)})

            status = "success" if not failed else ("partial" if synced else "failed")
            summary = {
                "run_date": run_date.isoformat(),
                "fund_count": len(fund_codes),
                "synced_count": len(synced),
                "failed_count": len(failed),
                "synced": synced,
                "portfolio_actual_results": actual_results,
                "failed": failed,
                "notice": "正式净值更新后，组合页按最新 FundNav 自动展示实际收益；未披露净值的基金会保留失败/待更新状态。",
            }
            _finish_job(db, run, status=status, summary=summary, error="；".join(item["error"] for item in failed[:3]))
            return {"job": JOB_NAV_UPDATE, "status": status, "summary": summary}
        except Exception as exc:
            summary = {"run_date": run_date.isoformat(), "failed": True}
            _finish_job(db, run, status="failed", summary=summary, error=str(exc))
            return {"job": JOB_NAV_UPDATE, "status": "failed", "error": str(exc)}


def run_daily_finance_news_summary_job(*, run_date: date | None = None, scheduled_for: datetime | None = None) -> dict[str, Any]:
    run_date = run_date or datetime.now(CN_TZ).date()
    with SessionLocal() as db:
        run = _start_job(
            db,
            JOB_NEWS_SUMMARY,
            _job_dedupe_key(JOB_NEWS_SUMMARY, run_date),
            run_date,
            scheduled_for,
        )
        if run is None:
            return {"job": JOB_NEWS_SUMMARY, "status": "skipped", "reason": "今日任务已经执行或已记录"}
        try:
            summary = daily_finance_summary(limit_per_keyword=3, time_range="today", strict_time=True)
            users = list(db.scalars(select(User).order_by(User.created_at)))
            created_notifications = 0
            for user in users:
                created = _create_notification(
                    db,
                    user_id=user.id,
                    notification_type="daily_finance_summary",
                    severity="info",
                    title=f"{run_date.isoformat()} 每日财经新闻摘要",
                    content=summary.get("summary_text") or "今日暂未检索到可汇总的财经新闻。",
                    dedupe_key=f"daily_finance_summary:{user.id}:{run_date.isoformat()}",
                    source=summary.get("source", ""),
                    metadata=summary,
                )
                if created:
                    created_notifications += 1
            job_summary = {
                "run_date": run_date.isoformat(),
                "summary": summary,
                "user_count": len(users),
                "created_notifications": created_notifications,
            }
            _finish_job(db, run, status="success", summary=job_summary)
            return {"job": JOB_NEWS_SUMMARY, "status": "success", "summary": job_summary}
        except Exception as exc:
            summary = {"run_date": run_date.isoformat(), "failed": True}
            _finish_job(db, run, status="failed", summary=summary, error=str(exc))
            return {"job": JOB_NEWS_SUMMARY, "status": "failed", "error": str(exc)}


def _is_major_announcement(title: str, category: str = "") -> bool:
    text = f"{title} {category}"
    return any(keyword in text for keyword in MAJOR_ANNOUNCEMENT_KEYWORDS)


def _announcement_severity(title: str) -> str:
    if any(keyword in title for keyword in ["清算", "终止", "暂停赎回", "异常波动"]):
        return "warning"
    if any(keyword in title for keyword in ["暂停申购", "限购", "基金经理变更", "持有人大会"]):
        return "attention"
    return "info"


def run_major_announcement_scan_job(*, lookback_days: int = 3) -> dict[str, Any]:
    now = datetime.now(CN_TZ)
    run_date = now.date()
    dedupe_key = f"{JOB_MAJOR_ANNOUNCEMENT_SCAN}:{now.strftime('%Y%m%d%H%M')}"
    with SessionLocal() as db:
        run = _start_job(db, JOB_MAJOR_ANNOUNCEMENT_SCAN, dedupe_key, run_date, now)
        if run is None:
            return {"job": JOB_MAJOR_ANNOUNCEMENT_SCAN, "status": "skipped", "reason": "本轮扫描已记录"}
        try:
            since = run_date - timedelta(days=max(1, lookback_days))
            holding_pairs = list(db.execute(select(Holding.user_id, Holding.fund_code).distinct().order_by(Holding.fund_code)))
            fund_to_users: dict[str, set[str]] = {}
            for user_id, fund_code in holding_pairs:
                fund_to_users.setdefault(fund_code, set()).add(user_id)

            scanned = 0
            matched = 0
            created_notifications = 0
            failed = []
            for fund_code, user_ids in fund_to_users.items():
                scanned += 1
                fund = db.get(Fund, fund_code)
                try:
                    announcements, _ = eastmoney_provider.fetch_fund_announcements(
                        fund_code,
                        page=1,
                        per_page=20,
                        announcement_type=0,
                    )
                except MarketDataError as exc:
                    failed.append({"fund_code": fund_code, "error": str(exc)})
                    continue
                except Exception as exc:
                    failed.append({"fund_code": fund_code, "error": str(exc)})
                    continue

                for item in announcements:
                    if item.publish_date and item.publish_date < since:
                        continue
                    if not _is_major_announcement(item.title, item.category):
                        continue
                    matched += 1
                    severity = _announcement_severity(item.title)
                    for user_id in user_ids:
                        created = _create_notification(
                            db,
                            user_id=user_id,
                            notification_type="major_fund_announcement",
                            severity=severity,
                            title=f"{fund.fund_name if fund else fund_code} 出现重要公告",
                            content=f"{item.title}（{item.publish_date.isoformat() if item.publish_date else '日期未知'}）",
                            related_fund_code=fund_code,
                            related_fund_name=fund.fund_name if fund else fund_code,
                            related_url=item.detail_url or item.pdf_url,
                            source=item.source,
                            dedupe_key=f"major_announcement:{user_id}:{fund_code}:{item.announcement_id}",
                            metadata={
                                "announcement_id": item.announcement_id,
                                "title": item.title,
                                "category": item.category,
                                "publish_date": item.publish_date.isoformat() if item.publish_date else None,
                                "pdf_url": item.pdf_url,
                            },
                        )
                        if created:
                            created_notifications += 1
            status = "success" if not failed else ("partial" if scanned else "failed")
            summary = {
                "run_date": run_date.isoformat(),
                "lookback_days": lookback_days,
                "fund_scanned_count": scanned,
                "matched_announcement_count": matched,
                "created_notifications": created_notifications,
                "failed": failed,
                "notice": "重大公告按标题关键词初筛，通知会按用户、基金、公告编号去重。",
            }
            _finish_job(db, run, status=status, summary=summary, error="；".join(item["error"] for item in failed[:3]))
            return {"job": JOB_MAJOR_ANNOUNCEMENT_SCAN, "status": status, "summary": summary}
        except Exception as exc:
            summary = {"run_date": run_date.isoformat(), "failed": True}
            _finish_job(db, run, status="failed", summary=summary, error=str(exc))
            return {"job": JOB_MAJOR_ANNOUNCEMENT_SCAN, "status": "failed", "error": str(exc)}


def run_due_daily_jobs(now: datetime | None = None) -> list[dict[str, Any]]:
    current = (now or datetime.now(CN_TZ)).astimezone(CN_TZ)
    today = current.date()
    jobs = [
        (
            JOB_NEWS_SUMMARY,
            settings.schedule_news_time,
            "08:30",
            lambda scheduled_for: run_daily_finance_news_summary_job(run_date=today, scheduled_for=scheduled_for),
        ),
        (
            JOB_ESTIMATE_DAILY,
            settings.schedule_estimate_time,
            "15:30",
            lambda scheduled_for: run_daily_portfolio_estimate_job(run_date=today, scheduled_for=scheduled_for),
        ),
        (
            JOB_NAV_UPDATE,
            settings.schedule_nav_time,
            "21:00",
            lambda scheduled_for: run_daily_official_nav_update_job(run_date=today, scheduled_for=scheduled_for),
        ),
    ]
    results = []
    for job_name, hhmm, fallback, runner in jobs:
        scheduled_for = _scheduled_datetime(today, hhmm, fallback)
        if current < scheduled_for:
            continue
        with SessionLocal() as db:
            if _job_exists(db, _job_dedupe_key(job_name, today)):
                continue
        results.append(runner(scheduled_for))
    return results


class BackgroundTaskScheduler:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._stop_event: asyncio.Event | None = None
        self._lock: asyncio.Lock | None = None
        self._last_announcement_scan_at: datetime | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def status(self) -> dict[str, Any]:
        return {
            "enabled": settings.scheduler_enabled,
            "running": self.running,
            "timezone": "Asia/Shanghai",
            "jobs": {
                JOB_NEWS_SUMMARY: settings.schedule_news_time,
                JOB_ESTIMATE_DAILY: settings.schedule_estimate_time,
                JOB_NAV_UPDATE: settings.schedule_nav_time,
                JOB_MAJOR_ANNOUNCEMENT_SCAN: f"every {settings.schedule_announcement_interval_minutes} minutes",
            },
            "last_announcement_scan_at": (
                self._last_announcement_scan_at.isoformat() if self._last_announcement_scan_at else None
            ),
        }

    async def start(self) -> None:
        if not settings.scheduler_enabled or self.running:
            return
        self._stop_event = asyncio.Event()
        self._lock = asyncio.Lock()
        self._task = asyncio.create_task(self._loop(), name="fund-manager-background-scheduler")

    async def stop(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        self._stop_event = None
        self._lock = None

    async def _loop(self) -> None:
        assert self._stop_event is not None
        while not self._stop_event.is_set():
            try:
                await self.run_once()
            except Exception:
                # 调度器不能因为单轮失败导致后续每日任务停止；具体失败会写入 job run。
                pass
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=60)
            except asyncio.TimeoutError:
                continue

    async def run_once(self) -> list[dict[str, Any]]:
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with self._lock:
            results = await asyncio.to_thread(run_due_daily_jobs)
            now = datetime.now(CN_TZ)
            interval = max(5, settings.schedule_announcement_interval_minutes)
            if (
                self._last_announcement_scan_at is None
                or now - self._last_announcement_scan_at >= timedelta(minutes=interval)
            ):
                results.append(await asyncio.to_thread(run_major_announcement_scan_job))
                self._last_announcement_scan_at = now
            return results


background_scheduler = BackgroundTaskScheduler()


def recent_job_runs(db: Session, *, job_name: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    statement = select(ScheduledJobRun).order_by(ScheduledJobRun.started_at.desc())
    if job_name:
        statement = statement.where(ScheduledJobRun.job_name == job_name)
    runs = list(db.scalars(statement.limit(max(1, min(limit, 200)))))
    return [
        {
            "id": item.id,
            "job_name": item.job_name,
            "run_date": item.run_date.isoformat(),
            "scheduled_for": item.scheduled_for.isoformat() if item.scheduled_for else None,
            "started_at": item.started_at.isoformat() if item.started_at else None,
            "finished_at": item.finished_at.isoformat() if item.finished_at else None,
            "status": item.status,
            "summary": _json_loads(item.summary_json),
            "error_message": item.error_message,
        }
        for item in runs
    ]
