from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Fund, Holding, Portfolio
from .providers.eastmoney import MarketDataError


POSITIVE_TERMS = [
    "利好",
    "上涨",
    "走强",
    "增长",
    "预增",
    "突破",
    "扩张",
    "中标",
    "获批",
    "回购",
    "降息",
    "降准",
    "减税",
    "放宽",
    "创新高",
    "景气",
]
NEGATIVE_TERMS = [
    "利空",
    "下跌",
    "走弱",
    "亏损",
    "暴跌",
    "处罚",
    "调查",
    "减持",
    "违约",
    "收紧",
    "风险",
    "召回",
    "不及预期",
    "下滑",
    "承压",
]
UNCERTAIN_TERMS = ["或", "可能", "预计", "传闻", "关注", "分歧", "震荡", "波动"]

DAILY_SUMMARY_KEYWORDS = [
    "A股",
    "基金",
    "央行",
    "美股",
    "港股",
    "人民币",
    "科技",
    "新能源",
    "医药",
]


def _first_portfolio(db: Session, user_id: str) -> Portfolio | None:
    return db.scalar(
        select(Portfolio)
        .where(Portfolio.user_id == user_id)
        .order_by(Portfolio.created_at)
        .limit(1)
    )


def _portfolio_holdings(db: Session, user_id: str, portfolio_id: str | None = None) -> tuple[Portfolio, list[Holding]]:
    portfolio = db.get(Portfolio, portfolio_id) if portfolio_id else _first_portfolio(db, user_id)
    if not portfolio or portfolio.user_id != user_id:
        raise MarketDataError("当前用户还没有可用投资组合")
    holdings = list(
        db.scalars(
            select(Holding)
            .where(Holding.user_id == user_id, Holding.portfolio_id == portfolio.id)
            .order_by(Holding.created_at)
        )
    )
    return portfolio, holdings


def _normalize_fund_keyword(value: str) -> str:
    cleaned = re.sub(r"[（(].*?[）)]", "", value or "")
    cleaned = re.sub(r"(?:A|B|C|D|E|I|H|Y|Z|A类|C类)$", "", cleaned)
    return cleaned.strip()


def _holding_keywords(fund: Fund | None, holding: Holding) -> list[str]:
    if fund is None:
        return [holding.fund_code]
    candidates = [
        _normalize_fund_keyword(fund.fund_name),
        fund.fund_company,
        fund.manager_name,
        holding.fund_code,
    ]
    result = []
    for item in candidates:
        value = (item or "").strip()
        if value and value not in result:
            result.append(value)
    return result


def classify_news_impact(title: str, summary: str = "") -> dict[str, Any]:
    text = f"{title} {summary}"
    positive_hits = [term for term in POSITIVE_TERMS if term in text]
    negative_hits = [term for term in NEGATIVE_TERMS if term in text]
    uncertain_hits = [term for term in UNCERTAIN_TERMS if term in text]
    score = len(positive_hits) - len(negative_hits)
    if score >= 2:
        direction = "positive"
        label = "偏利好"
    elif score <= -2:
        direction = "negative"
        label = "偏利空"
    elif score == 1 and not negative_hits:
        direction = "positive"
        label = "偏利好"
    elif score == -1 and not positive_hits:
        direction = "negative"
        label = "偏利空"
    elif positive_hits or negative_hits:
        direction = "mixed"
        label = "多空交织"
    elif uncertain_hits:
        direction = "uncertain"
        label = "不确定"
    else:
        direction = "neutral"
        label = "中性"
    return {
        "direction": direction,
        "label": label,
        "score": score,
        "positive_terms": positive_hits,
        "negative_terms": negative_hits,
        "uncertain_terms": uncertain_hits,
        "method": "keyword_rules",
        "notice": "新闻影响方向为关键词规则初筛，不代表确定的净值影响。",
    }


def _news_search(
    keyword: str,
    limit: int,
    *,
    time_range: str | None = None,
    strict_time: bool = False,
) -> dict[str, Any]:
    from .tools.agent_tools import news_search_tool

    return news_search_tool(keyword, limit=limit, time_range=time_range, strict_time=strict_time)


def _items_from_search(result: dict[str, Any]) -> list[dict[str, Any]]:
    if result.get("status") != "success":
        return []
    data = result.get("data") or {}
    items = data.get("items") or []
    return items if isinstance(items, list) else []


def _dedupe_news(items: list[dict[str, Any]], *, limit: int = 80) -> list[dict[str, Any]]:
    seen = set()
    result = []
    for item in items:
        key = item.get("url") or item.get("title")
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(item)
        if len(result) >= limit:
            break
    return result


def holding_related_news(
    db: Session,
    user_id: str,
    *,
    portfolio_id: str | None = None,
    limit_per_holding: int = 4,
    max_keywords_per_holding: int = 3,
    time_range: str | None = None,
    strict_time: bool = False,
) -> dict[str, Any]:
    portfolio, holdings = _portfolio_holdings(db, user_id, portfolio_id)
    if not holdings:
        return {
            "portfolio": {"id": portfolio.id, "name": portfolio.name},
            "holding_count": 0,
            "related_news": [],
            "groups": [],
            "failures": [],
            "notice": "当前组合没有持仓，无法关联持仓相关新闻。",
        }

    groups = []
    flattened = []
    failures = []
    for holding in holdings:
        fund = db.get(Fund, holding.fund_code)
        keywords = _holding_keywords(fund, holding)[:max_keywords_per_holding]
        fund_items = []
        date_filters = []
        for keyword in keywords:
            result = _news_search(
                keyword,
                limit_per_holding,
                time_range=time_range,
                strict_time=strict_time,
            )
            if result.get("status") != "success":
                failures.append(
                    {
                        "fund_code": holding.fund_code,
                        "keyword": keyword,
                        "error": result.get("error") or "新闻搜索失败",
                    }
                )
                continue
            data = result.get("data") or {}
            if data.get("date_filter"):
                date_filters.append({"keyword": keyword, **data["date_filter"]})
            for item in _items_from_search(result):
                impact = classify_news_impact(item.get("title") or "", item.get("summary") or "")
                enriched = {
                    **item,
                    "fund_code": holding.fund_code,
                    "fund_name": fund.fund_name if fund else holding.fund_code,
                    "matched_keyword": keyword,
                    "impact": impact,
                }
                fund_items.append(enriched)
                flattened.append(enriched)
        fund_items = _dedupe_news(fund_items, limit=limit_per_holding)
        groups.append(
            {
                "fund_code": holding.fund_code,
                "fund_name": fund.fund_name if fund else holding.fund_code,
                "keywords": keywords,
                "news_count": len(fund_items),
                "items": fund_items,
                "date_filters": date_filters,
            }
        )

    related = _dedupe_news(flattened, limit=max(20, len(holdings) * limit_per_holding))
    if not related and failures:
        raise MarketDataError(f"持仓相关新闻查询失败：{failures[0]['error']}")
    return {
        "portfolio": {"id": portfolio.id, "name": portfolio.name},
        "holding_count": len(holdings),
        "related_news": related,
        "groups": groups,
        "failures": failures,
        "time_range": time_range or "unspecified",
        "strict_time": strict_time,
        "as_of_date": datetime.now().date().isoformat(),
        "source": "eastmoney_news_search",
        "notice": (
            "相关新闻按基金名称、基金公司、基金经理等关键词检索；影响方向为规则初筛，需要人工复核。"
            "如果启用 strict_time，则缺少日期或不在指定日期范围的新闻会被丢弃。"
        ),
    }


def daily_finance_summary(
    *,
    limit_per_keyword: int = 3,
    keywords: list[str] | None = None,
    time_range: str | None = "today",
    strict_time: bool = True,
) -> dict[str, Any]:
    selected = keywords or DAILY_SUMMARY_KEYWORDS
    groups = []
    flattened = []
    failures = []
    for keyword in selected:
        result = _news_search(
            keyword,
            limit_per_keyword,
            time_range=time_range,
            strict_time=strict_time,
        )
        if result.get("status") != "success":
            failures.append({"keyword": keyword, "error": result.get("error") or "新闻搜索失败"})
            continue
        data = result.get("data") or {}
        items = []
        for item in _items_from_search(result):
            impact = classify_news_impact(item.get("title") or "", item.get("summary") or "")
            enriched = {**item, "keyword": keyword, "impact": impact}
            items.append(enriched)
            flattened.append(enriched)
        groups.append(
            {
                "keyword": keyword,
                "news_count": len(items),
                "items": items,
                "date_filter": data.get("date_filter"),
                "empty_reason": data.get("empty_reason"),
            }
        )

    highlights = _dedupe_news(flattened, limit=12)
    if not highlights and failures:
        raise MarketDataError(f"每日财经摘要查询失败：{failures[0]['error']}")
    return {
        "summary_date": datetime.now().date().isoformat(),
        "keywords": selected,
        "time_range": time_range or "unspecified",
        "strict_time": strict_time,
        "highlights": highlights,
        "groups": groups,
        "failures": failures,
        "source": "eastmoney_news_search",
        "summary_text": (
            "；".join(item["title"] for item in highlights[:5])
            if highlights
            else "今日暂未检索到可汇总的财经新闻。"
        ),
        "notice": "每日摘要由真实新闻搜索结果聚合生成，不代表完整新闻覆盖；如新闻源失败会在 failures 中列出。",
    }


def news_impact_analysis(
    db: Session,
    user_id: str,
    *,
    portfolio_id: str | None = None,
    limit_per_holding: int = 4,
    time_range: str | None = None,
    strict_time: bool = False,
) -> dict[str, Any]:
    related = holding_related_news(
        db,
        user_id,
        portfolio_id=portfolio_id,
        limit_per_holding=limit_per_holding,
        time_range=time_range,
        strict_time=strict_time,
    )
    direction_counts: dict[str, int] = {}
    impacted_funds: dict[str, dict[str, Any]] = {}
    for item in related.get("related_news", []):
        direction = (item.get("impact") or {}).get("direction") or "unknown"
        direction_counts[direction] = direction_counts.get(direction, 0) + 1
        fund_code = item.get("fund_code")
        if not fund_code:
            continue
        fund = impacted_funds.setdefault(
            fund_code,
            {
                "fund_code": fund_code,
                "fund_name": item.get("fund_name"),
                "news_count": 0,
                "positive": 0,
                "negative": 0,
                "mixed": 0,
                "neutral_or_uncertain": 0,
            },
        )
        fund["news_count"] += 1
        if direction == "positive":
            fund["positive"] += 1
        elif direction == "negative":
            fund["negative"] += 1
        elif direction == "mixed":
            fund["mixed"] += 1
        else:
            fund["neutral_or_uncertain"] += 1

    risk_flags = []
    if not related.get("related_news"):
        if strict_time and (time_range or "").lower() == "today":
            risk_flags.append("今天未检索到可关联到当前持仓基金的新闻，可能是新闻源暂未收录或关键词覆盖不完整。")
        elif time_range:
            risk_flags.append("指定日期范围内未检索到可关联到当前持仓基金的新闻，需要扩大时间范围或人工复核。")
        else:
            risk_flags.append("当前未检索到可关联到持仓基金的新闻，需要结合基金公告和市场行情继续复核。")
    if direction_counts.get("negative", 0):
        risk_flags.append("检索到偏利空新闻，需要关注相关基金短期波动和后续公告。")
    if direction_counts.get("mixed", 0):
        risk_flags.append("部分新闻呈现多空交织，不能简单按单条新闻判断基金净值方向。")
    if related.get("failures"):
        risk_flags.append("部分关键词新闻检索失败，新闻覆盖不完整。")
    if not risk_flags:
        risk_flags.append("当前相关新闻未触发明显负面新闻规则，但仍需结合持仓、估值和正式公告复核。")

    return {
        "portfolio": related.get("portfolio"),
        "analysis_date": datetime.now().date().isoformat(),
        "time_range": time_range or "unspecified",
        "strict_time": strict_time,
        "news_count": len(related.get("related_news", [])),
        "direction_counts": direction_counts,
        "impacted_funds": list(impacted_funds.values()),
        "top_news": related.get("related_news", [])[:10],
        "groups": related.get("groups", []),
        "failures": related.get("failures", []),
        "risk_flags": risk_flags,
        "source": related.get("source"),
        "notice": "新闻影响分析为规则初筛，不构成投资建议；实际净值影响需等待市场和基金公司披露数据验证。",
    }
