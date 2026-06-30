from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Fund, FundEstimateSnapshot, FundMarketProfile, FundNav, Holding, Portfolio
from .providers.eastmoney import EastMoneyProvider, MarketDataError, eastmoney_provider


CN_TZ = ZoneInfo("Asia/Shanghai")
OPEN_MORNING = time(9, 30)
CLOSE_MORNING = time(11, 30)
OPEN_AFTERNOON = time(13, 0)
CLOSE_AFTERNOON = time(15, 0)


def a_share_market_status(now: datetime | None = None, *, allow_after_close_snapshot: bool = False) -> dict:
    current = (now or datetime.now(CN_TZ)).astimezone(CN_TZ)
    current_time = current.time()
    today = current.date()
    if current.weekday() >= 5:
        status = "weekend_closed"
        is_open = False
        reason = "今天是周末，A 股休市，不能进行实时当日涨跌幅估算。"
    elif current_time < OPEN_MORNING:
        status = "before_open"
        is_open = False
        reason = "A 股尚未开盘，不能进行实时当日涨跌幅估算。"
    elif OPEN_MORNING <= current_time <= CLOSE_MORNING:
        status = "open"
        is_open = True
        reason = "A 股交易中，可基于实时行情进行估算。"
    elif CLOSE_MORNING < current_time < OPEN_AFTERNOON:
        status = "lunch_break"
        is_open = False
        reason = "A 股午间休市，暂不进行实时当日涨跌幅估算。"
    elif OPEN_AFTERNOON <= current_time <= CLOSE_AFTERNOON:
        status = "open"
        is_open = True
        reason = "A 股交易中，可基于实时行情进行估算。"
    elif allow_after_close_snapshot:
        status = "after_close_snapshot"
        is_open = True
        reason = "A 股已收盘，允许使用当日收盘个股行情生成盘后基金估算。"
    else:
        status = "after_close"
        is_open = False
        reason = "A 股已收盘，盘中实时估算停止，等待基金公司披露正式净值。"
    return {
        "is_open": is_open,
        "status": status,
        "reason": reason,
        "trade_date": today.isoformat(),
        "checked_at": current.isoformat(),
        "timezone": "Asia/Shanghai",
        "trading_sessions": ["09:30-11:30", "13:00-15:00"],
    }


def _previous_weekday(value: date) -> date:
    current = value - timedelta(days=1)
    while current.weekday() >= 5:
        current -= timedelta(days=1)
    return current


def _latest_nav_is_official_for_current_window(latest: FundNav | None, today: date, market_status: dict) -> bool:
    if latest is None:
        return False
    if latest.nav_date == today:
        return True
    if market_status["status"] in {"weekend_closed", "before_open"}:
        return latest.nav_date == _previous_weekday(today)
    return False


def _latest_nav(db: Session, fund_code: str) -> FundNav | None:
    return db.scalar(
        select(FundNav)
        .where(FundNav.fund_code == fund_code)
        .order_by(FundNav.nav_date.desc())
        .limit(1)
    )


def _safe_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _previous_nav(db: Session, fund_code: str, latest_date: date) -> FundNav | None:
    return db.scalar(
        select(FundNav)
        .where(FundNav.fund_code == fund_code, FundNav.nav_date < latest_date)
        .order_by(FundNav.nav_date.desc())
        .limit(1)
    )


def _record_estimate_snapshot(db: Session, result: dict) -> None:
    if not result.get("available") or not result.get("is_estimate"):
        return
    if result.get("estimated_return") is None:
        return
    estimate_date = _safe_date(result.get("estimate_date"))
    if estimate_date is None:
        return
    current = db.scalar(
        select(FundEstimateSnapshot)
        .where(
            FundEstimateSnapshot.fund_code == result["fund_code"],
            FundEstimateSnapshot.estimate_date == estimate_date,
        )
        .limit(1)
    )
    if current is None:
        current = FundEstimateSnapshot(
            fund_code=result["fund_code"],
            estimate_date=estimate_date,
        )
        db.add(current)
    current.fund_name = result.get("fund_name") or result["fund_code"]
    current.estimated_return = float(result.get("estimated_return") or 0)
    current.estimated_return_pct = float(result.get("estimated_return_pct") or 0)
    current.coverage_ratio = float(result.get("coverage_ratio") or 0)
    current.confidence = float(result.get("confidence") or 0)
    current.method = result.get("method") or "realtime_top_holding_weighted"
    current.latest_nav_date = _safe_date(result.get("latest_nav_date"))
    current.quote_status = result.get("estimate_status") or "estimated"
    current.market_status = (result.get("market_status") or {}).get("status") or ""
    current.components_json = json.dumps(result.get("components") or [], ensure_ascii=False, default=str)
    current.notice = result.get("notice") or ""
    db.commit()


def _actual_nav_estimate(
    db: Session,
    fund: Fund,
    latest: FundNav,
    *,
    shares: float | None,
    today: date,
    market_status: dict,
) -> dict:
    previous = _previous_nav(db, fund.fund_code, latest.nav_date)
    actual_profit = None
    if shares is not None and previous is not None:
        actual_profit = round(shares * (latest.unit_nav - previous.unit_nav), 2)
    return {
        "fund_code": fund.fund_code,
        "fund_name": fund.fund_name,
        "estimate_status": "actual_nav_available",
        "available": True,
        "is_estimate": False,
        "estimate_date": latest.nav_date.isoformat(),
        "trade_date": latest.nav_date.isoformat(),
        "estimated_return": round(latest.daily_return, 6),
        "estimated_return_pct": round(latest.daily_return * 100, 4),
        "estimated_profit": actual_profit,
        "estimated_nav": latest.unit_nav,
        "estimated_nav_basis_date": previous.nav_date.isoformat() if previous else None,
        "latest_nav": latest.unit_nav,
        "latest_nav_date": latest.nav_date.isoformat(),
        "daily_return_date": latest.nav_date.isoformat(),
        "coverage_ratio": 1.0,
        "confidence": 1.0,
        "method": "official_nav",
        "market_status": market_status,
        "components": [],
        "notice": f"该基金 {latest.nav_date.isoformat()} 正式净值已更新，预估收益已切换为实际当日收益。",
        "risk_notice": "正式净值以基金公司披露为准。",
    }


def estimate_fund_today(
    db: Session,
    fund_code: str,
    *,
    shares: float | None = None,
    provider: EastMoneyProvider | None = None,
    now: datetime | None = None,
    allow_after_close_snapshot: bool = False,
) -> dict:
    provider = provider or eastmoney_provider
    fund = db.get(Fund, fund_code)
    if fund is None:
        raise MarketDataError(f"未找到基金 {fund_code}")

    market_status = a_share_market_status(now, allow_after_close_snapshot=allow_after_close_snapshot)
    today = date.fromisoformat(market_status["trade_date"])
    latest = _latest_nav(db, fund_code)
    if _latest_nav_is_official_for_current_window(latest, today, market_status):
        return _actual_nav_estimate(
            db,
            fund,
            latest,
            shares=shares,
            today=today,
            market_status=market_status,
        )

    if not market_status["is_open"]:
        return {
            "fund_code": fund.fund_code,
            "fund_name": fund.fund_name,
            "estimate_status": market_status["status"],
            "available": False,
            "is_estimate": True,
            "estimate_date": today.isoformat(),
            "trade_date": today.isoformat(),
            "estimated_return": None,
            "estimated_return_pct": None,
            "estimated_profit": None,
            "estimated_nav": None,
            "estimated_nav_basis_date": latest.nav_date.isoformat() if latest else None,
            "latest_nav": latest.unit_nav if latest else None,
            "latest_nav_date": latest.nav_date.isoformat() if latest else None,
            "daily_return_date": latest.nav_date.isoformat() if latest else None,
            "coverage_ratio": 0,
            "confidence": 0,
            "method": "realtime_top_holding_weighted",
            "market_status": market_status,
            "components": [],
            "notice": market_status["reason"],
            "risk_notice": "非交易时段不使用上一交易日行情冒充实时预测。",
        }

    holdings = provider.fetch_fund_stock_holdings(fund_code, limit=10)
    quote_by_secid = {}
    if hasattr(provider, "fetch_security_quotes"):
        quote_by_secid = provider.fetch_security_quotes([item.secid for item in holdings])
    components = []
    estimated_return = 0.0
    coverage = 0.0
    stale_quotes = []
    for item in holdings:
        quote = quote_by_secid.get(item.secid) or provider.fetch_security_quote(item.secid)
        if quote.quote_date != today:
            stale_quotes.append(
                {
                    "stock_code": item.stock_code,
                    "stock_name": item.stock_name,
                    "quote_date": quote.quote_date.isoformat() if quote.quote_date else None,
                }
            )
            continue
        weight = item.weight_pct / 100
        contribution = weight * quote.change_rate
        estimated_return += contribution
        coverage += weight
        components.append(
            {
                "stock_code": item.stock_code,
                "stock_name": item.stock_name or quote.name,
                "secid": item.secid,
                "weight_pct": round(item.weight_pct, 4),
                "quote_name": quote.name,
                "price": quote.price,
                "change_rate": quote.change_rate,
                "change_pct": quote.change_pct,
                "contribution_rate": round(contribution, 6),
                "contribution_pct": round(contribution * 100, 4),
                "quote_time": quote.quote_time,
                "quote_date": quote.quote_date.isoformat() if quote.quote_date else None,
                "quote_source": quote.source,
                "holding_report_date": item.report_date.isoformat() if item.report_date else None,
            }
        )

    if not components:
        return {
            "fund_code": fund.fund_code,
            "fund_name": fund.fund_name,
            "estimate_status": "no_realtime_quotes",
            "available": False,
            "is_estimate": True,
            "estimate_date": today.isoformat(),
            "trade_date": today.isoformat(),
            "estimated_return": None,
            "estimated_return_pct": None,
            "estimated_profit": None,
            "estimated_nav": None,
            "estimated_nav_basis_date": latest.nav_date.isoformat() if latest else None,
            "latest_nav": latest.unit_nav if latest else None,
            "latest_nav_date": latest.nav_date.isoformat() if latest else None,
            "daily_return_date": latest.nav_date.isoformat() if latest else None,
            "coverage_ratio": 0,
            "confidence": 0,
            "method": "realtime_top_holding_weighted",
            "market_status": market_status,
            "components": [],
            "stale_quotes": stale_quotes,
            "notice": "未取得当日实时重仓股行情，不能进行实时估算。",
            "risk_notice": "不使用非当日行情进行估算。",
        }

    estimated_profit = None
    estimated_nav = None
    if shares is not None and latest is not None:
        estimated_profit = round(shares * latest.unit_nav * estimated_return, 2)
    if latest is not None:
        estimated_nav = round(latest.unit_nav * (1 + estimated_return), 4)

    profile = db.get(FundMarketProfile, fund_code)
    confidence = min(0.85, 0.25 + coverage)
    if coverage < 0.2:
        confidence = min(confidence, 0.35)
    elif coverage < 0.4:
        confidence = min(confidence, 0.55)

    result = {
        "fund_code": fund.fund_code,
        "fund_name": fund.fund_name,
        "estimate_status": "estimated",
        "available": True,
        "is_estimate": True,
        "estimate_date": today.isoformat(),
        "trade_date": today.isoformat(),
        "estimated_return": round(estimated_return, 6),
        "estimated_return_pct": round(estimated_return * 100, 4),
        "estimated_profit": estimated_profit,
        "estimated_nav": estimated_nav,
        "estimated_nav_basis_date": latest.nav_date.isoformat() if latest else None,
        "latest_nav": latest.unit_nav if latest else None,
        "latest_nav_date": latest.nav_date.isoformat() if latest else None,
        "daily_return_date": today.isoformat(),
        "coverage_ratio": round(coverage, 6),
        "coverage_pct": round(coverage * 100, 2),
        "confidence": round(confidence, 2),
        "method": "realtime_top_holding_weighted",
        "market_status": market_status,
        "components": components,
        "stale_quotes": stale_quotes,
        "benchmark": profile.benchmark if profile else "",
        "notice": "估算基于公开披露前十大重仓股权重与当日实时个股涨跌幅，未覆盖未披露持仓、调仓和费用影响。",
        "risk_notice": "基金持仓披露存在滞后，估算值可能与正式净值明显偏离；不构成投资建议。",
    }
    if market_status["status"] == "after_close_snapshot":
        result["method"] = "after_close_top_holding_weighted"
        result["notice"] = "盘后估算基于公开披露前十大重仓股权重与当日收盘个股涨跌幅，未覆盖未披露持仓、调仓和费用影响。"
    _record_estimate_snapshot(db, result)
    return result


def estimate_portfolio_today(
    db: Session,
    portfolio_id: str,
    user_id: str,
    *,
    provider: EastMoneyProvider | None = None,
    now: datetime | None = None,
    allow_after_close_snapshot: bool = False,
) -> dict:
    provider = provider or eastmoney_provider
    market_status = a_share_market_status(now, allow_after_close_snapshot=allow_after_close_snapshot)
    portfolio = db.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id, Portfolio.user_id == user_id)
    )
    if portfolio is None:
        raise MarketDataError("投资组合不存在")
    holdings = list(
        db.scalars(
            select(Holding)
            .where(Holding.portfolio_id == portfolio_id, Holding.user_id == user_id)
            .order_by(Holding.created_at)
        )
    )
    results = []
    total_estimated_profit = 0.0
    available_count = 0
    total_market_value = 0.0
    for holding in holdings:
        latest = _latest_nav(db, holding.fund_code)
        if latest:
            total_market_value += holding.shares * latest.unit_nav
        try:
            item = estimate_fund_today(
                db,
                holding.fund_code,
                shares=holding.shares,
                provider=provider,
                now=now,
                allow_after_close_snapshot=allow_after_close_snapshot,
            )
        except MarketDataError as exc:
            item = {
                "fund_code": holding.fund_code,
                "estimate_status": "failed",
                "available": False,
                "estimated_profit": None,
                "estimated_return": None,
                "notice": str(exc),
            }
        if item.get("available") and item.get("estimated_profit") is not None:
            total_estimated_profit += item["estimated_profit"]
            available_count += 1
        results.append(item)

    if not holdings:
        status = "empty"
        notice = "当前组合没有持仓。"
    elif available_count == len(holdings):
        status = "available"
        notice = "组合内基金均已取得当日估算或正式净值结果。"
    elif available_count:
        status = "partial"
        notice = "组合内部分基金可估算，其余基金暂不可估算。"
    else:
        first_notice = next((item.get("notice") for item in results if item.get("notice")), "")
        status = "unavailable"
        notice = first_notice or "当前组合暂不可估算。"

    available_dates = [
        item.get("daily_return_date") or item.get("estimate_date")
        for item in results
        if item.get("available") and (item.get("daily_return_date") or item.get("estimate_date"))
    ]
    estimate_date = max(available_dates) if available_dates else market_status["trade_date"]

    return {
        "portfolio_id": portfolio_id,
        "estimate_status": status,
        "estimate_date": estimate_date,
        "market_trade_date": market_status["trade_date"],
        "checked_at": market_status["checked_at"],
        "available_count": available_count,
        "holding_count": len(holdings),
        "estimated_profit": round(total_estimated_profit, 2) if available_count else None,
        "estimated_return": (
            round(total_estimated_profit / total_market_value, 6)
            if available_count and total_market_value
            else None
        ),
        "items": results,
        "notice": notice,
    }


def estimate_error_backtest(
    db: Session,
    *,
    fund_code: str | None = None,
    limit: int = 100,
) -> dict:
    statement = select(FundEstimateSnapshot).order_by(FundEstimateSnapshot.estimate_date.desc())
    if fund_code:
        statement = statement.where(FundEstimateSnapshot.fund_code == fund_code)
    snapshots = list(db.scalars(statement.limit(max(1, min(limit, 500)))))

    rows = []
    pending = []
    for snapshot in snapshots:
        actual = db.scalar(
            select(FundNav)
            .where(
                FundNav.fund_code == snapshot.fund_code,
                FundNav.nav_date == snapshot.estimate_date,
            )
            .limit(1)
        )
        if actual is None:
            pending.append(
                {
                    "fund_code": snapshot.fund_code,
                    "fund_name": snapshot.fund_name,
                    "estimate_date": snapshot.estimate_date.isoformat(),
                    "estimated_return": snapshot.estimated_return,
                    "status": "pending_actual_nav",
                    "notice": "该估算日期尚未入库正式净值，无法计算误差。",
                }
            )
            continue
        error = snapshot.estimated_return - actual.daily_return
        rows.append(
            {
                "fund_code": snapshot.fund_code,
                "fund_name": snapshot.fund_name,
                "estimate_date": snapshot.estimate_date.isoformat(),
                "estimated_return": round(snapshot.estimated_return, 6),
                "estimated_return_pct": round(snapshot.estimated_return * 100, 4),
                "actual_return": round(actual.daily_return, 6),
                "actual_return_pct": round(actual.daily_return * 100, 4),
                "error": round(error, 6),
                "error_pct": round(error * 100, 4),
                "absolute_error": round(abs(error), 6),
                "absolute_error_pct": round(abs(error) * 100, 4),
                "direction_correct": (
                    snapshot.estimated_return == 0
                    and actual.daily_return == 0
                    or snapshot.estimated_return * actual.daily_return > 0
                ),
                "coverage_ratio": snapshot.coverage_ratio,
                "confidence": snapshot.confidence,
                "method": snapshot.method,
                "latest_nav_date_at_estimate": snapshot.latest_nav_date.isoformat() if snapshot.latest_nav_date else None,
                "snapshot_updated_at": snapshot.updated_at.isoformat() if snapshot.updated_at else None,
            }
        )

    evaluated_count = len(rows)
    mean_abs_error = (
        round(sum(item["absolute_error"] for item in rows) / evaluated_count, 6)
        if evaluated_count
        else None
    )
    direction_accuracy = (
        round(sum(1 for item in rows if item["direction_correct"]) / evaluated_count, 4)
        if evaluated_count
        else None
    )
    return {
        "fund_code": fund_code,
        "evaluated_count": evaluated_count,
        "pending_count": len(pending),
        "mean_absolute_error": mean_abs_error,
        "mean_absolute_error_pct": round(mean_abs_error * 100, 4) if mean_abs_error is not None else None,
        "direction_accuracy": direction_accuracy,
        "items": rows,
        "pending_items": pending,
        "notice": (
            "误差回测只统计系统实际保存过的盘中估算快照，不会生成历史模拟估算。"
            if snapshots
            else "暂无估算快照；需要先在交易时段产生真实估算，等正式净值入库后才能回测。"
        ),
    }
