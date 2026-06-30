from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Document, DocumentChunk, Fund, FundNav, Holding, Portfolio, PortfolioEstimateSnapshot, Transaction


DISCLAIMER = (
    "本系统生成的内容基于演示数据、用户录入数据和模型分析结果，仅供学习研究和辅助参考，"
    "不构成任何投资建议、买卖建议或收益承诺。基金有风险，投资需谨慎，实际基金净值以基金公司正式披露为准。"
)

CN_TZ = ZoneInfo("Asia/Shanghai")


def _json_loads(value: str | None) -> dict:
    try:
        data = json.loads(value or "{}")
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _latest_portfolio_estimate_snapshot(db: Session, portfolio_id: str, user_id: str) -> dict | None:
    today = datetime.now(CN_TZ).date()
    snapshot = db.scalar(
        select(PortfolioEstimateSnapshot)
        .where(
            PortfolioEstimateSnapshot.portfolio_id == portfolio_id,
            PortfolioEstimateSnapshot.user_id == user_id,
            PortfolioEstimateSnapshot.estimate_date == today,
        )
        .order_by(PortfolioEstimateSnapshot.updated_at.desc())
        .limit(1)
    )
    if snapshot is None:
        return None
    data = _json_loads(snapshot.summary_json)
    return {
        **data,
        "estimate_status": snapshot.estimate_status,
        "estimate_date": snapshot.estimate_date.isoformat(),
        "estimated_profit": snapshot.estimated_profit,
        "estimated_return": snapshot.estimated_return,
        "available_count": snapshot.available_count,
        "holding_count": snapshot.holding_count,
        "snapshot_method": snapshot.method,
        "snapshot_updated_at": snapshot.updated_at.isoformat() if snapshot.updated_at else None,
        "notice": f"使用后台定时任务保存的组合预估快照。{snapshot.notice}",
    }


def _should_use_saved_estimate_snapshot(estimate: dict) -> bool:
    if not estimate:
        return True
    if estimate.get("estimated_profit") is not None:
        return False
    return estimate.get("estimate_status") in {
        "failed",
        "unavailable",
        "weekend_closed",
        "before_open",
        "after_close",
        "no_realtime_quotes",
        None,
        "",
    }


def ensure_portfolio_owner(db: Session, portfolio_id: str, user_id: str) -> Portfolio:
    portfolio = db.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id, Portfolio.user_id == user_id)
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail="投资组合不存在")
    return portfolio


def ensure_fund(db: Session, fund_code: str) -> Fund:
    fund = db.get(Fund, fund_code)
    if not fund:
        raise HTTPException(status_code=404, detail=f"未找到基金 {fund_code}")
    return fund


def latest_nav(db: Session, fund_code: str) -> FundNav | None:
    return db.scalar(
        select(FundNav)
        .where(FundNav.fund_code == fund_code)
        .order_by(FundNav.nav_date.desc())
        .limit(1)
    )


def holding_to_dict(db: Session, holding: Holding, total_market_value: float = 0) -> dict:
    from .market_service import get_fund_metrics

    fund = db.get(Fund, holding.fund_code)
    nav = latest_nav(db, holding.fund_code)
    metrics = get_fund_metrics(db, holding.fund_code)
    unit_nav = nav.unit_nav if nav else holding.average_cost
    market_value = holding.shares * unit_nav
    profit = market_value - holding.cost_amount
    return {
        "id": holding.id,
        "portfolio_id": holding.portfolio_id,
        "fund_code": holding.fund_code,
        "fund_name": fund.fund_name if fund else holding.fund_code,
        "shares": round(holding.shares, 4),
        "cost_amount": round(holding.cost_amount, 2),
        "average_cost": round(holding.average_cost, 4),
        "latest_nav": round(unit_nav, 4),
        "nav_date": nav.nav_date.isoformat() if nav else None,
        "market_value": round(market_value, 2),
        "profit": round(profit, 2),
        "return_rate": round(profit / holding.cost_amount, 6) if holding.cost_amount else 0,
        "position_ratio": round(market_value / total_market_value, 6) if total_market_value else 0,
        "account_type": holding.account_type,
        "notes": holding.notes,
        "data_source": fund.data_source if fund else "user",
        "daily_return_date": metrics.get("latest_nav_date"),
        **metrics,
    }


def get_portfolio_summary(db: Session, portfolio_id: str, user_id: str) -> dict:
    portfolio = ensure_portfolio_owner(db, portfolio_id, user_id)
    holdings = list(
        db.scalars(
            select(Holding)
            .where(Holding.portfolio_id == portfolio_id, Holding.user_id == user_id)
            .order_by(Holding.created_at)
        )
    )
    base = [holding_to_dict(db, item) for item in holdings]
    total_market_value = sum(item["market_value"] for item in base)
    enriched = [holding_to_dict(db, item, total_market_value) for item in holdings]
    total_cost = sum(item["cost_amount"] for item in enriched)
    floating_profit = total_market_value - total_cost
    transactions = list(
        db.scalars(
            select(Transaction)
            .where(
                Transaction.portfolio_id == portfolio_id,
                Transaction.user_id == user_id,
            )
            .order_by(Transaction.transaction_date, Transaction.created_at)
        )
    )
    ledgers: dict[str, dict[str, float]] = {}
    total_buy_amount = 0.0
    realized_profit = 0.0
    dividend_income = 0.0
    for tx in transactions:
        ledger = ledgers.setdefault(tx.fund_code, {"shares": 0.0, "cost": 0.0})
        tx_type = tx.transaction_type.lower()
        if tx_type == "buy":
            bought_shares = tx.shares or (tx.amount / tx.nav if tx.nav else 0)
            buy_cost = (tx.amount or bought_shares * tx.nav) + tx.fee
            ledger["shares"] += bought_shares
            ledger["cost"] += buy_cost
            total_buy_amount += buy_cost
        elif tx_type == "sell" and ledger["shares"] > 0:
            sold = min(tx.shares, ledger["shares"])
            average = ledger["cost"] / ledger["shares"]
            proceeds = tx.amount or sold * tx.nav
            realized_profit += proceeds - tx.fee - average * sold
            ledger["shares"] -= sold
            ledger["cost"] = max(0, ledger["cost"] - average * sold)
        elif tx_type == "dividend":
            dividend_income += tx.amount
        elif tx_type == "manual_adjust":
            ledger["shares"] = tx.shares
            ledger["cost"] = tx.amount
    total_profit = floating_profit + realized_profit + dividend_income
    invested_base = max(total_buy_amount, total_cost)
    max_position = max((item["position_ratio"] for item in enriched), default=0)
    risk_flags = []
    if max_position > 0.4:
        risk_flags.append("单只基金仓位超过 40%，组合集中度较高")
    if len(enriched) == 1:
        risk_flags.append("组合仅包含一只基金，分散度较低")
    if not risk_flags:
        risk_flags.append("当前未触发基础集中度风险规则")
    data_sources = sorted({item["data_source"] for item in enriched})
    live_data = bool(enriched) and all(source == "eastmoney" for source in data_sources)
    try:
        from .estimation import estimate_portfolio_today

        estimate = estimate_portfolio_today(db, portfolio_id, user_id)
    except Exception as exc:
        estimate = {
            "estimate_status": "failed",
            "estimate_date": None,
            "estimated_profit": None,
            "estimated_return": None,
            "checked_at": None,
            "items": [],
            "notice": f"预估收益暂不可用：{exc}",
        }
    if _should_use_saved_estimate_snapshot(estimate):
        saved_estimate = _latest_portfolio_estimate_snapshot(db, portfolio_id, user_id)
        if saved_estimate is not None:
            estimate = saved_estimate
    estimates_by_code = {item.get("fund_code"): item for item in estimate.get("items", [])}
    for item in enriched:
        estimate_item = estimates_by_code.get(item["fund_code"], {})
        item["estimated_return_today"] = estimate_item.get("estimated_return")
        item["estimated_return_pct_today"] = estimate_item.get("estimated_return_pct")
        item["estimated_profit_today"] = estimate_item.get("estimated_profit")
        item["estimate_status"] = estimate_item.get("estimate_status")
        item["estimate_date"] = estimate_item.get("estimate_date")
        item["estimate_is_intraday"] = estimate_item.get("is_estimate")
        item["estimate_notice"] = estimate_item.get("notice")
    profit_leaders = sorted(enriched, key=lambda item: item.get("profit", 0), reverse=True)
    top_profit_fund = profit_leaders[0] if profit_leaders else None
    worst_profit_fund = profit_leaders[-1] if profit_leaders else None
    hhi = round(sum((item.get("position_ratio") or 0) ** 2 for item in enriched), 6)

    return {
        "portfolio": {
            "id": portfolio.id,
            "name": portfolio.name,
            "description": portfolio.description,
        },
        "total_market_value": round(total_market_value, 2),
        "total_cost": round(total_cost, 2),
        "floating_profit": round(floating_profit, 2),
        "realized_profit": round(realized_profit, 2),
        "dividend_income": round(dividend_income, 2),
        "estimated_profit": estimate.get("estimated_profit"),
        "estimated_return": estimate.get("estimated_return"),
        "estimate_date": estimate.get("estimate_date"),
        "estimate_status": estimate.get("estimate_status"),
        "estimate_checked_at": estimate.get("checked_at"),
        "estimate_notice": estimate.get("notice"),
        "total_profit": round(total_profit, 2),
        "total_return_rate": round(total_profit / invested_base, 6) if invested_base else 0,
        "total_invested": round(invested_base, 2),
        "total_buy_amount": round(total_buy_amount, 2),
        "holding_count": len(enriched),
        "holdings": enriched,
        "contribution_summary": {
            "top_profit_fund": (
                {
                    "fund_code": top_profit_fund["fund_code"],
                    "fund_name": top_profit_fund["fund_name"],
                    "profit": top_profit_fund["profit"],
                    "return_rate": top_profit_fund["return_rate"],
                }
                if top_profit_fund
                else None
            ),
            "worst_profit_fund": (
                {
                    "fund_code": worst_profit_fund["fund_code"],
                    "fund_name": worst_profit_fund["fund_name"],
                    "profit": worst_profit_fund["profit"],
                    "return_rate": worst_profit_fund["return_rate"],
                }
                if worst_profit_fund
                else None
            ),
            "position_hhi": hhi,
            "position_hhi_level": "high" if hhi >= 0.35 else ("medium" if hhi >= 0.2 else "low"),
            "basis": "基于当前持仓市值占比和用户成本计算，不包含行业穿透和重仓股重合度。",
        },
        "risk_flags": risk_flags,
        "data_sources": data_sources,
        "live_data": live_data,
        "data_notice": (
            "当前组合净值来自东方财富公开基金数据，正式净值以基金公司披露为准。"
            if live_data
            else "组合中仍包含演示数据，可在基金研究页同步真实净值。"
        ),
        "disclaimer": DISCLAIMER,
    }


def recalculate_holding(db: Session, portfolio_id: str, user_id: str, fund_code: str) -> None:
    transactions = list(
        db.scalars(
            select(Transaction)
            .where(
                Transaction.portfolio_id == portfolio_id,
                Transaction.user_id == user_id,
                Transaction.fund_code == fund_code,
            )
            .order_by(Transaction.transaction_date, Transaction.created_at)
        )
    )
    shares = 0.0
    cost = 0.0
    for tx in transactions:
        tx_type = tx.transaction_type.lower()
        if tx_type == "buy":
            bought_shares = tx.shares or (tx.amount / tx.nav if tx.nav else 0)
            shares += bought_shares
            cost += (tx.amount or bought_shares * tx.nav) + tx.fee
        elif tx_type == "sell" and shares > 0:
            sold = min(tx.shares, shares)
            average = cost / shares if shares else 0
            shares -= sold
            cost = max(0, cost - average * sold)
        elif tx_type == "manual_adjust":
            shares = tx.shares
            cost = tx.amount
    holding = db.scalar(
        select(Holding).where(
            Holding.portfolio_id == portfolio_id,
            Holding.fund_code == fund_code,
        )
    )
    if shares <= 1e-8:
        if holding:
            db.delete(holding)
        return
    if not holding:
        holding = Holding(
            user_id=user_id,
            portfolio_id=portfolio_id,
            fund_code=fund_code,
            shares=shares,
            cost_amount=cost,
            average_cost=cost / shares if shares else 0,
        )
        db.add(holding)
    else:
        holding.shares = shares
        holding.cost_amount = cost
        holding.average_cost = cost / shares if shares else 0


def add_manual_adjustment(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    fund_code: str,
    shares: float,
    cost_amount: float,
    notes: str,
) -> Transaction:
    transaction = Transaction(
        user_id=user_id,
        portfolio_id=portfolio_id,
        fund_code=fund_code,
        transaction_type="manual_adjust",
        transaction_date=date.today(),
        amount=cost_amount,
        shares=shares,
        nav=cost_amount / shares if shares else 0,
        fee=0,
        notes=notes,
    )
    db.add(transaction)
    return transaction


def fund_detail(db: Session, fund_code: str) -> dict:
    fund = ensure_fund(db, fund_code)
    navs = list(
        db.scalars(
            select(FundNav)
            .where(FundNav.fund_code == fund_code)
            .order_by(FundNav.nav_date)
        )
    )
    current = navs[-1] if navs else None
    first = navs[0] if navs else None
    period_return = (
        current.unit_nav / first.unit_nav - 1
        if current and first and first.unit_nav
        else 0
    )
    peak = 0.0
    max_drawdown = 0.0
    returns = []
    for nav in navs:
        peak = max(peak, nav.unit_nav)
        if peak:
            max_drawdown = min(max_drawdown, nav.unit_nav / peak - 1)
        returns.append(nav.daily_return)
    volatility = math.sqrt(sum((x - (sum(returns) / len(returns))) ** 2 for x in returns) / len(returns)) if returns else 0
    avg_daily_return = sum(returns) / len(returns) if returns else 0
    annualized_return = (1 + avg_daily_return) ** 252 - 1 if returns else 0
    annualized_volatility = volatility * math.sqrt(252) if volatility else 0
    sharpe_ratio = annualized_return / annualized_volatility if annualized_volatility else None
    calmar_ratio = annualized_return / abs(max_drawdown) if max_drawdown < 0 else None
    return {
        "fund_code": fund.fund_code,
        "fund_name": fund.fund_name,
        "fund_type": fund.fund_type,
        "fund_company": fund.fund_company,
        "manager_name": fund.manager_name,
        "establish_date": fund.establish_date.isoformat() if fund.establish_date else None,
        "risk_level": fund.risk_level,
        "management_fee": fund.management_fee,
        "custodian_fee": fund.custodian_fee,
        "latest_nav": current.unit_nav if current else None,
        "nav_date": current.nav_date.isoformat() if current else None,
        "sample_period_return": round(period_return, 6),
        "sample_max_drawdown": round(max_drawdown, 6),
        "sample_volatility": round(volatility, 6),
        "sample_annualized_return": round(annualized_return, 6),
        "sample_annualized_volatility": round(annualized_volatility, 6),
        "sample_sharpe_ratio": round(sharpe_ratio, 4) if sharpe_ratio is not None else None,
        "sample_calmar_ratio": round(calmar_ratio, 4) if calmar_ratio is not None else None,
        "data_source": fund.data_source,
        "data_notice": (
            "指标基于当前已入库净值序列计算，真实分析前请确认基金已同步东方财富正式净值。"
            if fund.data_source == "eastmoney"
            else "指标基于内置演示净值序列计算，不代表实时市场数据。"
        ),
    }


def split_text(text: str, size: int = 400, overlap: int = 60) -> list[str]:
    from .rag.chunker import chunk_text

    return [chunk.content for chunk in chunk_text(text, target_tokens=size, overlap_tokens=overlap)]


def token_counts(text: str) -> Counter:
    normalized = text.lower()
    words = re.findall(r"[a-z0-9]{2,}|[\u4e00-\u9fff]", normalized)
    bigrams = [
        normalized[i : i + 2]
        for i in range(len(normalized) - 1)
        if re.match(r"^[\u4e00-\u9fff]{2}$", normalized[i : i + 2])
    ]
    return Counter(words + bigrams)


def cosine_score(left: Counter, right: Counter) -> float:
    if not left or not right:
        return 0.0
    dot = sum(value * right.get(key, 0) for key, value in left.items())
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    return dot / (left_norm * right_norm) if left_norm and right_norm else 0.0


def search_documents(
    db: Session,
    query: str,
    fund_code: str | None = None,
    doc_types: list[str] | None = None,
    top_k: int = 5,
) -> list[dict]:
    from .rag.retriever import hybrid_search

    results = hybrid_search(
        db,
        query=query,
        fund_code=fund_code,
        doc_types=doc_types,
        top_k=top_k,
    )
    return [item.to_dict() for item in results]


def build_fund_report(db: Session, fund_code: str) -> dict:
    detail = fund_detail(db, fund_code)
    sources = search_documents(db, f"{detail['fund_name']} 基金经理 后市 风险 持仓", fund_code, top_k=3)
    source_lines = [
        f"[{index}] {item['title']}：{item['content'][:100]}…"
        for index, item in enumerate(sources, 1)
    ]
    report = (
        f"# {detail['fund_name']}（{fund_code}）MVP 分析报告\n\n"
        f"## 基础信息\n"
        f"- 类型：{detail['fund_type']}；管理人：{detail['fund_company']}；基金经理：{detail['manager_name']}。\n"
        f"- 最新演示净值：{detail['latest_nav']}（{detail['nav_date']}），风险等级：{detail['risk_level']}。\n\n"
        f"## 演示区间表现\n"
        f"- 区间收益率：{detail['sample_period_return']:.2%}。\n"
        f"- 最大回撤：{detail['sample_max_drawdown']:.2%}；日收益波动率：{detail['sample_volatility']:.2%}。\n\n"
        f"## 资料检索\n"
        f"{chr(10).join(source_lines) if source_lines else '当前资料不足，未检索到可引用文档。'}\n\n"
        f"## 风险提示\n{DISCLAIMER}"
    )
    return {"fund": detail, "report": report, "sources": sources, "disclaimer": DISCLAIMER}
