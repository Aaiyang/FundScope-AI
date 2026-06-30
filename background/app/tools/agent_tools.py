from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm import ChatPromptTemplate, LLMError, llm_client
from ..market_service import BENCHMARKS, get_fund_metrics, sync_fund_data
from ..models import Fund, FundMarketProfile, FundNav, Holding, Portfolio, Transaction
from ..providers.eastmoney import MarketDataError, eastmoney_provider
from ..rag.retriever import hybrid_search
from ..services import DISCLAIMER, fund_detail, holding_to_dict


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    status: str = "available"


TOOL_CATALOG = [
    ToolSpec("FundInfoTool", "查询基金基础信息"),
    ToolSpec("FundNavTool", "查询基金净值"),
    ToolSpec("HoldingTool", "查询用户持仓"),
    ToolSpec("TransactionTool", "查询买入卖出记录"),
    ToolSpec("MarketIndexTool", "查询指数行情"),
    ToolSpec("SectorTool", "查询东方财富热门主题行情"),
    ToolSpec("StockQuoteTool", "查询重仓股行情"),
    ToolSpec("NewsSearchTool", "查询财经新闻"),
    ToolSpec("DailyFinanceSummaryTool", "生成每日财经摘要"),
    ToolSpec("NewsImpactTool", "分析持仓相关新闻影响"),
    ToolSpec("AnnouncementSearchTool", "查询基金公告"),
    ToolSpec("VectorSearchTool", "执行 RAG 向量检索"),
    ToolSpec("PortfolioRiskTool", "计算组合风险"),
    ToolSpec("FundEstimateTool", "估算基金当日涨跌幅"),
    ToolSpec("ReportGenerateTool", "生成分析报告"),
    ToolSpec("ComplianceCheckTool", "检查输出合规性"),
]


def tool_catalog() -> list[dict[str, str]]:
    return [spec.__dict__ for spec in TOOL_CATALOG]


def _success(name: str, data: Any, **extra: Any) -> dict[str, Any]:
    return {"tool": name, "status": "success", "data": data, **extra}


def _failed(name: str, error: str, **extra: Any) -> dict[str, Any]:
    return {"tool": name, "status": "failed", "error": error, **extra}


def _reserved(name: str, reason: str) -> dict[str, Any]:
    return {"tool": name, "status": "reserved", "reason": reason}


def re_split_keywords(value: str) -> list[str]:
    parts = re.split(r"[\s,，、;；|/]+", value.strip())
    if len(parts) == 1 and len(parts[0]) > 6:
        return [parts[0]]
    return [part for part in parts if part]


def _ensure_fund_synced(db: Session, fund_code: str, *, history_days: int = 1095) -> dict[str, Any] | None:
    """Ensure a fund exists locally by syncing from the configured real provider.

    This uses the existing EastMoney data provider. If EastMoney cannot return
    the fund, the caller should surface that failure explicitly instead of
    falling back to mock/demo data.
    """

    if not fund_code or not fund_code.isdigit() or len(fund_code) != 6:
        raise MarketDataError("基金代码必须为6位数字")
    has_fund = db.get(Fund, fund_code) is not None
    has_nav = (
        db.scalar(
            select(FundNav.fund_code)
            .where(FundNav.fund_code == fund_code)
            .limit(1)
        )
        is not None
    )
    if has_fund and has_nav:
        return None
    return sync_fund_data(db, fund_code, history_days=history_days)


def _fund_exists_locally(db: Session, fund_code: str) -> bool:
    return db.get(Fund, fund_code) is not None


def fund_info_tool(db: Session, fund_code: str) -> dict[str, Any]:
    sync_result = None
    try:
        try:
            sync_result = _ensure_fund_synced(db, fund_code)
        except MarketDataError as exc:
            # fund_detail may still succeed if the local fund exists but one of
            # the remote enrichment endpoints failed. Only fail immediately
            # when the fund is still absent locally.
            if not _fund_exists_locally(db, fund_code):
                return _failed(
                    "FundInfoTool",
                    f"本地未找到基金 {fund_code}，且东方财富同步失败：{exc}",
                    fund_code=fund_code,
                    data_source="eastmoney",
                )
        detail = fund_detail(db, fund_code)
        profile = db.get(FundMarketProfile, fund_code)
        metrics = get_fund_metrics(db, fund_code)
        return _success(
            "FundInfoTool",
            {
                **detail,
                **metrics,
                "benchmark": profile.benchmark if profile else "",
                "index_code": profile.index_code if profile else "",
                "index_name": profile.index_name if profile else "",
                "auto_synced": bool(sync_result),
                "sync_result": sync_result,
            },
        )
    except HTTPException as exc:
        return _failed("FundInfoTool", str(exc.detail), fund_code=fund_code)
    except Exception as exc:
        return _failed("FundInfoTool", str(exc), fund_code=fund_code)


def fund_nav_tool(db: Session, fund_code: str, limit: int = 60) -> dict[str, Any]:
    sync_result = None

    def _query_navs() -> list[FundNav]:
        return list(
            db.scalars(
                select(FundNav)
                .where(FundNav.fund_code == fund_code)
                .order_by(FundNav.nav_date.desc())
                .limit(limit)
            )
        )

    navs = _query_navs()
    if not navs:
        try:
            sync_result = _ensure_fund_synced(db, fund_code, history_days=max(365, limit * 3))
            navs = _query_navs()
        except MarketDataError as exc:
            return _failed(
                "FundNavTool",
                f"本地未找到基金 {fund_code} 的净值记录，且东方财富同步失败：{exc}",
                fund_code=fund_code,
                data_source="eastmoney",
            )
    if not navs:
        return _failed(
            "FundNavTool",
            f"东方财富同步完成但仍未取得基金 {fund_code} 的净值记录",
            fund_code=fund_code,
            data_source="eastmoney",
            sync_result=sync_result,
        )
    ordered = list(reversed(navs))
    return _success(
        "FundNavTool",
        {
            "fund_code": fund_code,
            "latest": {
                "nav_date": navs[0].nav_date.isoformat(),
                "unit_nav": navs[0].unit_nav,
                "accumulated_nav": navs[0].accumulated_nav,
                "daily_return": navs[0].daily_return,
            },
            "points": [
                {
                    "nav_date": item.nav_date.isoformat(),
                    "unit_nav": item.unit_nav,
                    "accumulated_nav": item.accumulated_nav,
                    "daily_return": item.daily_return,
                }
                for item in ordered
            ],
            "auto_synced": bool(sync_result),
            "sync_result": sync_result,
        },
    )


def _first_portfolio(db: Session, user_id: str) -> Portfolio | None:
    return db.scalar(
        select(Portfolio)
        .where(Portfolio.user_id == user_id)
        .order_by(Portfolio.created_at)
        .limit(1)
    )


def holding_tool(db: Session, user_id: str, portfolio_id: str | None = None) -> dict[str, Any]:
    portfolio = db.get(Portfolio, portfolio_id) if portfolio_id else _first_portfolio(db, user_id)
    if not portfolio or portfolio.user_id != user_id:
        return _failed("HoldingTool", "当前用户还没有可用投资组合")

    holdings = list(
        db.scalars(
            select(Holding)
            .where(Holding.portfolio_id == portfolio.id, Holding.user_id == user_id)
            .order_by(Holding.created_at)
        )
    )
    total = sum(holding_to_dict(db, item)["market_value"] for item in holdings)
    return _success(
        "HoldingTool",
        {
            "portfolio": {
                "id": portfolio.id,
                "name": portfolio.name,
                "description": portfolio.description,
            },
            "holdings": [holding_to_dict(db, item, total) for item in holdings],
            "holding_count": len(holdings),
            "total_market_value": round(total, 2),
        },
    )


def transaction_tool(
    db: Session,
    user_id: str,
    portfolio_id: str | None = None,
    fund_code: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    portfolio = db.get(Portfolio, portfolio_id) if portfolio_id else _first_portfolio(db, user_id)
    if not portfolio or portfolio.user_id != user_id:
        return _failed("TransactionTool", "当前用户还没有可用投资组合")
    statement = select(Transaction).where(
        Transaction.portfolio_id == portfolio.id,
        Transaction.user_id == user_id,
    )
    if fund_code:
        statement = statement.where(Transaction.fund_code == fund_code)
    items = list(
        db.scalars(
            statement.order_by(Transaction.transaction_date.desc(), Transaction.created_at.desc()).limit(limit)
        )
    )
    return _success(
        "TransactionTool",
        {
            "portfolio_id": portfolio.id,
            "fund_code": fund_code,
            "transactions": [
                {
                    "id": item.id,
                    "fund_code": item.fund_code,
                    "transaction_type": item.transaction_type,
                    "transaction_date": item.transaction_date.isoformat(),
                    "amount": item.amount,
                    "shares": item.shares,
                    "nav": item.nav,
                    "fee": item.fee,
                    "notes": item.notes,
                }
                for item in items
            ],
            "transaction_count": len(items),
        },
    )


INDEX_ALIASES = {
    "csi300": "000300",
    "沪深300": "000300",
    "chinext": "399006",
    "创业板指数": "399006",
    "szse": "399001",
    "深证指数": "399001",
    "sse": "000001",
    "上证指数": "000001",
}


def market_index_tool(index_code: str) -> dict[str, Any]:
    normalized = INDEX_ALIASES.get(index_code, index_code)
    try:
        quote = eastmoney_provider.fetch_index_quote(normalized)
    except MarketDataError as exc:
        return _failed("MarketIndexTool", str(exc), index_code=normalized)
    if quote is None:
        return _failed("MarketIndexTool", f"未找到指数 {normalized} 的行情", index_code=normalized)
    return _success("MarketIndexTool", quote)


THEME_API_BASE = "https://api.fund.eastmoney.com"
THEME_PERIOD_LABELS = {
    "D": "实时/当日",
    "W": "近1周",
    "M": "近1月",
    "Q": "近3月",
    "Y": "近1年",
    "SY": "今年来",
}
THEME_FUND_SORT_FIELDS = {
    "D": "RZDF",
    "W": "SYL_Z",
    "M": "SYL_Y",
    "Q": "SYL_3Y",
    "Y": "SYL_1N",
    "SY": "SYL_JN",
}
THEME_GENERIC_KEYWORDS = {"热门主题", "主题基金", "主题", "板块", "板块排行", "主题排行", "排行榜"}
EASTMONEY_SEARCH_API_URL = "https://search-api-web.eastmoney.com/search/jsonp"
FUND_COMPANY_PREFIXES = [
    "前海开源",
    "华泰柏瑞",
    "红土创新",
    "中欧基金",
    "易方达",
    "广发基金",
    "南方基金",
    "华夏基金",
    "嘉实基金",
    "富国基金",
    "汇添富",
    "招商基金",
    "鹏华基金",
    "景顺长城",
    "银华基金",
    "工银瑞信",
    "交银施罗德",
    "兴证全球",
    "国泰基金",
    "华宝基金",
    "博时基金",
    "天弘基金",
    "中信保诚",
    "摩根士丹利",
    "大成基金",
    "信达澳亚",
    "国投瑞银",
    "华安基金",
    "建信基金",
    "农银汇理",
    "民生加银",
    "中银基金",
    "财通",
    "华商",
    "信澳",
    "东吴",
    "摩根",
    "诺安",
    "万家",
    "银河",
    "长城",
    "长信",
    "海富通",
    "宝盈",
    "中邮",
    "国联安",
]


def _safe_float(value: Any) -> float | None:
    if value in (None, "", "--"):
        return None
    try:
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> int | None:
    if value in (None, "", "--"):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _theme_api(path: str, params: dict[str, Any]) -> dict[str, Any]:
    payload = eastmoney_provider._get_json(
        f"{THEME_API_BASE}{path}",
        params,
        "https://fund.eastmoney.com/ztjj/",
        {"Accept": "application/json,*/*"},
    )
    err_code = payload.get("ErrCode", 0)
    if err_code not in (0, "0", None):
        raise MarketDataError(f"东方财富热门主题接口异常：{payload.get('ErrMsg') or err_code}")
    return payload


def _jsonp_api(url: str, params: dict[str, Any], referer: str) -> dict[str, Any]:
    query = urlencode(params)
    text = eastmoney_provider._get_text(f"{url}?{query}", referer)
    match = re.match(r"^[\w$]+\((?P<payload>.*)\)\s*;?\s*$", text, re.S)
    raw_payload = match.group("payload") if match else text
    try:
        return json.loads(raw_payload)
    except json.JSONDecodeError as exc:
        raise MarketDataError("东方财富 JSONP 响应解析失败") from exc


def _detect_theme_period(keyword: str) -> str:
    if any(item in keyword for item in ["今年来", "年初至今"]):
        return "SY"
    if any(item in keyword for item in ["近一年", "近1年", "一年", "1年"]):
        return "Y"
    if any(item in keyword for item in ["近三月", "近3月", "三月", "3月", "季度"]):
        return "Q"
    if any(item in keyword for item in ["近一月", "近1月", "一月", "1月", "本月"]):
        return "M"
    if any(item in keyword for item in ["近一周", "近1周", "一周", "1周", "本周"]):
        return "W"
    if any(item in keyword for item in ["今天", "今日", "当日", "实时"]):
        return "D"
    return "Y"


def _clean_theme_keyword(keyword: str) -> str:
    value = keyword.strip()
    for token in [
        "东方财富",
        "热门主题",
        "主题基金",
        "板块排行",
        "主题排行",
        "排行榜",
        "主题",
        "板块",
        "行情",
        "走势",
        "涨跌幅",
        "涨幅",
        "跌幅",
        "近一年",
        "近1年",
        "一年",
        "1年",
        "近三月",
        "近3月",
        "三月",
        "3月",
        "近一月",
        "近1月",
        "一月",
        "1月",
        "近一周",
        "近1周",
        "一周",
        "1周",
        "本周",
        "本月",
        "今年来",
        "年初至今",
        "今天",
        "今日",
        "当日",
        "实时",
        "排名",
        "排行",
        "看看",
        "查询",
        "查一下",
        "看一下",
        "帮我",
        "怎么样",
        "如何",
        "一下",
    ]:
        value = value.replace(token, "")
    return value.strip(" ：:，,。?？")


def _fetch_hot_theme_list(period: str, *, limit: int = 200) -> list[dict[str, Any]]:
    payload = _theme_api(
        "/ztjj/GetZTJJListNew",
        {
            "tt": "0",
            "dt": "syl",
            "st": period if period in THEME_PERIOD_LABELS else "Y",
        },
    )
    rows = payload.get("Data") or []
    if not isinstance(rows, list):
        raise MarketDataError("东方财富热门主题榜单响应格式异常")
    return rows[:limit]


def _fetch_theme_catalog() -> list[dict[str, Any]]:
    payload = _theme_api("/ZTJJ/GetBKListByBKTypeNew", {})
    data = payload.get("Data") or {}
    if not isinstance(data, dict):
        raise MarketDataError("东方财富主题索引响应格式异常")
    rows: list[dict[str, Any]] = []
    for category_key, category_name in [
        ("hy1", "行业"),
        ("hy2", "细分行业"),
        ("gn", "概念主题"),
    ]:
        for item in data.get(category_key) or []:
            if not isinstance(item, dict):
                continue
            rows.append(
                {
                    "code": item.get("INDEXCODE"),
                    "name": item.get("INDEXNAME"),
                    "category": category_name,
                    "raw": item,
                }
            )
    return rows


def _fetch_theme_detail(theme_code: str) -> dict[str, Any]:
    payload = _theme_api("/ZTJJ/GetBKDetailInfoNew", {"tp": theme_code})
    data = payload.get("Data") or {}
    if not data:
        raise MarketDataError(f"未找到东方财富热门主题详情：{theme_code}")
    return data


def _fund_company_name(fund_name: str) -> str:
    name = fund_name.strip()
    for prefix in sorted(FUND_COMPANY_PREFIXES, key=len, reverse=True):
        if name.startswith(prefix):
            return prefix.removesuffix("基金")
    match = re.match(r"^[\u4e00-\u9fa5]{2,4}", name)
    return match.group(0) if match else "未知基金公司"


def _fund_strategy_key(fund_name: str) -> str:
    name = re.sub(r"[（(].*?[）)]", "", fund_name.strip())
    name = re.sub(r"(?:人民币|美元|港币|联接基金)?(?:A|B|C|D|E|F|H|I|Y|Z)$", "", name)
    name = re.sub(r"(?:A类|B类|C类|D类|E类|H类|I类|Y类)$", "", name)
    name = re.sub(r"(?:后端|前端)$", "", name)
    return name


def _annotate_theme_fund(row: dict[str, Any], *, raw_rank: int) -> dict[str, Any]:
    fund_name = str(row.get("SHORTNAME") or "")
    return {
        "raw_rank": raw_rank,
        "fund_code": str(row.get("FCODE") or ""),
        "fund_name": fund_name,
        "fund_company": _fund_company_name(fund_name),
        "strategy_key": _fund_strategy_key(fund_name),
        "fund_type": str(row.get("FTYPE") or ""),
        "nav_date": row.get("SYRQ"),
        "unit_nav": _safe_float(row.get("DWJZ")),
        "daily_return_pct": _safe_float(row.get("RZDF")),
        "week_return_pct": _safe_float(row.get("SYL_Z")),
        "month_return_pct": _safe_float(row.get("SYL_Y")),
        "three_month_return_pct": _safe_float(row.get("SYL_3Y")),
        "six_month_return_pct": _safe_float(row.get("SYL_6Y")),
        "one_year_return_pct": _safe_float(row.get("SYL_1N")),
        "three_year_return_pct": _safe_float(row.get("SYL_3N")),
        "year_to_date_return_pct": _safe_float(row.get("SYL_JN")),
        "since_inception_return_pct": _safe_float(row.get("SYL_LN")),
        "relation": _safe_float(row.get("RELATION") or row.get("CORR_1Y")),
        "is_buyable": str(row.get("ISBUY") or "") not in {"0", ""},
        "source": "eastmoney_theme_related_fund",
    }


def _fetch_theme_related_funds(theme_code: str, period: str, *, limit: int = 40) -> list[dict[str, Any]]:
    payload = _theme_api(
        "/ZTJJ/GetBKRelTopicFundNew",
        {
            "sort": THEME_FUND_SORT_FIELDS.get(period, "SYL_1N"),
            "sorttype": "DESC",
            "pageindex": 1,
            "pagesize": limit,
            "tp": theme_code,
            "isbuy": 0,
        },
    )
    rows = payload.get("Data") or []
    if not isinstance(rows, list):
        raise MarketDataError("东方财富主题关联基金响应格式异常")
    return [_annotate_theme_fund(row, raw_rank=index) for index, row in enumerate(rows[:limit], start=1)]


def _dedupe_theme_funds(funds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = set()
    result = []
    for fund in funds:
        key = fund.get("strategy_key") or fund.get("fund_name") or fund.get("fund_code")
        if key in seen:
            continue
        seen.add(key)
        item = {**fund, "dedupe_rank": len(result) + 1}
        result.append(item)
    return result


def _diversify_theme_funds(
    funds: list[dict[str, Any]],
    *,
    limit: int = 8,
    max_per_company: int = 2,
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    company_counts: dict[str, int] = {}

    for fund in funds:
        company = str(fund.get("fund_company") or "未知基金公司")
        if company_counts.get(company, 0) >= max_per_company:
            continue
        selected.append(
            {
                **fund,
                "display_rank": len(selected) + 1,
                "selection_reason": "同一基金公司最多展示 2 只，且 A/C 份额已去重后的代表基金",
            }
        )
        company_counts[company] = company_counts.get(company, 0) + 1
        if len(selected) >= limit:
            return selected

    selected_codes = {item.get("fund_code") for item in selected}
    for fund in funds:
        if fund.get("fund_code") in selected_codes:
            continue
        selected.append(
            {
                **fund,
                "display_rank": len(selected) + 1,
                "selection_reason": "补足展示数量的去重基金",
            }
        )
        if len(selected) >= limit:
            break
    return selected


def _build_theme_fund_views(raw_funds: list[dict[str, Any]]) -> dict[str, Any]:
    deduped = _dedupe_theme_funds(raw_funds)
    diversified = _diversify_theme_funds(deduped)
    company_distribution: dict[str, int] = {}
    for fund in raw_funds:
        company = str(fund.get("fund_company") or "未知基金公司")
        company_distribution[company] = company_distribution.get(company, 0) + 1
    return {
        "related_funds": diversified,
        "dedup_related_funds": deduped[:20],
        "raw_related_funds": raw_funds[:20],
        "related_fund_display_policy": {
            "default_list": "related_funds",
            "raw_list": "raw_related_funds",
            "dedup_list": "dedup_related_funds",
            "raw_sort": "东方财富接口原始排序，按当前阶段收益率倒序",
            "dedupe_rule": "同一策略基金的 A/C 等份额只展示首个收益排序靠前份额",
            "diversify_rule": "默认展示列表同一基金公司最多 2 只，减少单一公司扎堆",
            "raw_count": len(raw_funds),
            "dedup_count": len(deduped),
            "display_count": len(diversified),
            "raw_company_distribution": company_distribution,
        },
    }


def _theme_summary(row: dict[str, Any], *, rank: int | None = None) -> dict[str, Any]:
    code = str(row.get("INDEXCODE") or row.get("SEC_CODE") or "")
    name = str(row.get("INDEXNAME") or row.get("SEC_NAME") or "")
    return {
        "code": code,
        "name": name,
        "rank": rank,
        "returns": {
            "daily_pct": _safe_float(row.get("D")),
            "week_pct": _safe_float(row.get("W")),
            "month_pct": _safe_float(row.get("M")),
            "three_month_pct": _safe_float(row.get("Q")),
            "one_year_pct": _safe_float(row.get("Y")),
            "year_to_date_pct": _safe_float(row.get("SY")),
        },
        "ranks": {
            "week": row.get("RANKW"),
            "month": row.get("RANKM"),
            "three_month": row.get("RANKQ"),
            "one_year": row.get("RANKY"),
            "year_to_date": row.get("RANKSY"),
        },
        "rank_counts": {
            "week": row.get("WSC"),
            "month": row.get("MSC"),
            "three_month": row.get("QSC"),
            "one_year": row.get("YSC"),
            "year_to_date": row.get("SYSC"),
        },
        "source": "eastmoney_fund_hot_theme",
    }


def _match_theme(keyword: str, hot_rows: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    cleaned = _clean_theme_keyword(keyword)
    if not cleaned:
        return None, []
    normalized = cleaned.lower()
    by_code: dict[str, dict[str, Any]] = {}
    for rank, row in enumerate(hot_rows, start=1):
        code = str(row.get("INDEXCODE") or "")
        if code:
            by_code[code] = {
                "code": code,
                "name": str(row.get("INDEXNAME") or ""),
                "category": "热门主题",
                "rank": rank,
                "raw": row,
            }
    for item in _fetch_theme_catalog():
        code = str(item.get("code") or "")
        if code and code not in by_code:
            by_code[code] = item

    scored = []
    for item in by_code.values():
        code = str(item.get("code") or "")
        name = str(item.get("name") or "")
        name_lower = name.lower()
        code_lower = code.lower()
        if normalized in {name_lower, code_lower}:
            scored.append((0, item))
        elif normalized and (normalized in name_lower or name_lower in normalized):
            scored.append((1, item))
    scored.sort(key=lambda pair: (pair[0], pair[1].get("rank") or 999999))
    candidates = [item for _, item in scored[:8]]
    return (candidates[0] if candidates else None), candidates


QUOTE_FIELDS = "f43,f44,f45,f46,f47,f48,f57,f58,f60,f86,f170,f171"
QUOTE_ULIST_FIELDS = "f2,f3,f5,f6,f12,f13,f14,f15,f16,f17,f18,f124"
EASTMONEY_SUGGEST_TOKEN = "D43BF722C8E33BD8A8D9541CDA97573E"


def _quote_divisor(data: dict[str, Any], secid: str = "") -> int:
    if secid.startswith("116."):
        return 1000
    code = str(data.get("f57") or "")
    # A-share stocks, CN indices and EastMoney BK boards use two decimal places.
    # ETF/LOF funds were handled separately in market_service with a 1000 divisor.
    if code.startswith(("15", "16", "50", "51", "52", "56", "58")) and len(code) == 6:
        return 1000
    return 100


def _parse_eastmoney_quote(secid: str, data: dict[str, Any], *, quote_type: str) -> dict[str, Any]:
    if not data:
        raise MarketDataError(f"行情为空：{secid}")
    divisor = _quote_divisor(data, secid)
    timestamp = int(data.get("f86") or 0)
    return {
        "secid": secid,
        "code": str(data.get("f57") or ""),
        "name": str(data.get("f58") or ""),
        "quote_type": quote_type,
        "price": round((data.get("f43") or 0) / divisor, 4),
        "open": round((data.get("f46") or 0) / divisor, 4),
        "high": round((data.get("f44") or 0) / divisor, 4),
        "low": round((data.get("f45") or 0) / divisor, 4),
        "previous_close": round((data.get("f60") or 0) / divisor, 4),
        "change_rate": round((data.get("f170") or 0) / 10000, 6),
        "change_pct": round((data.get("f170") or 0) / 100, 2),
        "amplitude_pct": round((data.get("f171") or 0) / 100, 2),
        "volume": int(data.get("f47") or 0),
        "turnover": round(float(data.get("f48") or 0), 2),
        "quote_time": timestamp,
        "source": "eastmoney_quote",
    }


def _parse_eastmoney_ulist_quote(secid: str, data: dict[str, Any], *, quote_type: str) -> dict[str, Any]:
    if not data:
        raise MarketDataError(f"行情为空：{secid}")
    timestamp = int(data.get("f124") or 0)
    price = _safe_float(data.get("f2")) or 0
    high = _safe_float(data.get("f15")) or 0
    low = _safe_float(data.get("f16")) or 0
    open_price = _safe_float(data.get("f17")) or 0
    previous_close = _safe_float(data.get("f18")) or 0
    change_pct = _safe_float(data.get("f3")) or 0
    amplitude_pct = round((high - low) / previous_close * 100, 2) if previous_close and high and low else 0
    return {
        "secid": secid,
        "code": str(data.get("f12") or secid.split(".")[-1]),
        "name": str(data.get("f14") or ""),
        "quote_type": quote_type,
        "price": price,
        "open": open_price,
        "high": high,
        "low": low,
        "previous_close": previous_close,
        "change_rate": round(change_pct / 100, 6),
        "change_pct": change_pct,
        "amplitude_pct": amplitude_pct,
        "volume": int(data.get("f5") or 0),
        "turnover": round(float(data.get("f6") or 0), 2),
        "quote_time": timestamp,
        "source": "eastmoney_quote_ulist",
    }


def _fetch_quote(secid: str, *, quote_type: str) -> dict[str, Any]:
    try:
        payload = eastmoney_provider._get_json(
            eastmoney_provider.quote_list_url,
            {
                "secids": secid,
                "fields": QUOTE_ULIST_FIELDS,
                "fltt": "2",
                "invt": "2",
                "ut": "bd1d9ddb04089700cf9c27f6f7426281",
            },
            "https://quote.eastmoney.com/",
        )
        rows = (payload.get("data") or {}).get("diff") or []
        if not rows:
            raise MarketDataError(f"未找到 {secid} 的行情")
        return _parse_eastmoney_ulist_quote(secid, rows[0], quote_type=quote_type)
    except MarketDataError as primary_error:
        payload = eastmoney_provider._get_json(
            eastmoney_provider.quote_url,
            {"secid": secid, "fields": QUOTE_FIELDS},
            "https://quote.eastmoney.com/",
        )
        data = payload.get("data")
        if not data:
            raise MarketDataError(f"实时行情列表接口失败：{primary_error}；备用接口未找到 {secid} 的行情") from primary_error
        return _parse_eastmoney_quote(secid, data, quote_type=quote_type)


def _suggest(keyword: str, *, count: int = 20) -> list[dict[str, Any]]:
    payload = eastmoney_provider._get_json(
        "https://searchapi.eastmoney.com/api/suggest/get",
        {
            "input": keyword,
            "type": 14,
            "count": count,
            "token": EASTMONEY_SUGGEST_TOKEN,
        },
        "https://quote.eastmoney.com/",
    )
    table = payload.get("QuotationCodeTable") or {}
    rows = table.get("Data") or []
    return rows if isinstance(rows, list) else []


def _market_id_from_code(code: str) -> str:
    if code.startswith(("6", "5", "9")):
        return "1"
    return "0"


def _fetch_fund_stock_secids(fund_code: str, *, limit: int = 10) -> list[str]:
    normalized = fund_code.strip()
    if not re.fullmatch(r"\d{6}", normalized):
        raise MarketDataError(f"基金代码格式错误：{fund_code}")
    text = eastmoney_provider._get_text(
        eastmoney_provider.history_url.format(fund_code=normalized),
        f"https://fund.eastmoney.com/{normalized}.html",
    )
    try:
        secids = eastmoney_provider._extract_json_variable(text, "stockCodesNew")
    except MarketDataError as exc:
        raise MarketDataError(f"未找到基金 {normalized} 的重仓股代码") from exc
    if not isinstance(secids, list):
        raise MarketDataError(f"基金 {normalized} 重仓股代码响应格式异常")
    return [str(item) for item in secids if item][:limit]


def sector_tool(sector_name: str, period: str | None = None) -> dict[str, Any]:
    keyword = sector_name.strip()
    if not keyword:
        return _failed("SectorTool", "缺少板块关键词")
    try:
        selected_period = period if period in THEME_PERIOD_LABELS else _detect_theme_period(keyword)
        hot_rows = _fetch_hot_theme_list(selected_period)
        top_themes = [
            _theme_summary(row, rank=rank)
            for rank, row in enumerate(hot_rows[:30], start=1)
        ]
        cleaned = _clean_theme_keyword(keyword)
        if not cleaned or keyword in THEME_GENERIC_KEYWORDS:
            return _success(
                "SectorTool",
                {
                    "keyword": keyword,
                    "mode": "hot_theme_rank",
                    "selected_period": {
                        "key": selected_period,
                        "label": THEME_PERIOD_LABELS[selected_period],
                    },
                    "top_themes": top_themes,
                    "source": "eastmoney_fund_hot_theme_rank",
                    "notice": "这里的 SectorTool 口径为天天基金/东方财富“主题基金-热门主题”，不是普通行业指数行情。",
                },
            )

        matched, candidates = _match_theme(keyword, hot_rows)
        if not matched:
            return {
                "tool": "SectorTool",
                "status": "empty",
                "keyword": keyword,
                "selected_period": {
                    "key": selected_period,
                    "label": THEME_PERIOD_LABELS[selected_period],
                },
                "top_themes": top_themes[:10],
                "error": "未匹配到东方财富主题基金热门主题代码",
                "source": "eastmoney_fund_hot_theme",
            }
        theme_code = str(matched.get("code") or "")
        detail = _fetch_theme_detail(theme_code)
        raw_related_funds = _fetch_theme_related_funds(theme_code, selected_period)
        related_fund_views = _build_theme_fund_views(raw_related_funds)
        selected_return = _safe_float(detail.get(selected_period))
        return _success(
            "SectorTool",
            {
                "keyword": keyword,
                "mode": "hot_theme_detail",
                "matched": {
                    "code": theme_code,
                    "name": matched.get("name") or detail.get("INDEXNAME"),
                    "category": matched.get("category"),
                },
                "selected_period": {
                    "key": selected_period,
                    "label": THEME_PERIOD_LABELS[selected_period],
                    "return_pct": selected_return,
                    "rank": matched.get("rank") or detail.get(f"RANK{selected_period}"),
                },
                "theme": _theme_summary(detail, rank=matched.get("rank")),
                **related_fund_views,
                "candidates": [
                    {
                        "code": item.get("code"),
                        "name": item.get("name"),
                        "category": item.get("category"),
                        "rank": item.get("rank"),
                    }
                    for item in candidates
                ],
                "top_themes": top_themes[:10],
                "source": "eastmoney_fund_hot_theme",
                "notice": "这里的 SectorTool 口径为天天基金/东方财富“主题基金-热门主题”，不是普通行业指数行情。",
            },
        )
    except MarketDataError as exc:
        return _failed("SectorTool", str(exc), keyword=keyword)


def stock_quote_tool(stock_codes: list[str] | None = None, *, fund_code: str | None = None) -> dict[str, Any]:
    inputs = list(stock_codes or [])
    if fund_code:
        try:
            inputs.extend(_fetch_fund_stock_secids(fund_code))
        except MarketDataError as exc:
            return _failed("StockQuoteTool", str(exc), fund_code=fund_code)
    inputs = list(dict.fromkeys(str(item).strip() for item in inputs if str(item).strip()))
    if not inputs:
        return _failed("StockQuoteTool", "缺少股票代码、名称或基金代码")
    quotes = []
    failed = []
    for raw_code in inputs[:20]:
        code = str(raw_code).strip()
        if not code:
            continue
        try:
            if "." in code:
                secid = code
                matched = {"code": code.split(".")[-1], "quote_id": secid, "classify": "explicit"}
            elif code.isdigit() and len(code) == 6:
                secid = f"{_market_id_from_code(code)}.{code}"
                matched = {"code": code, "quote_id": secid, "classify": "AStock"}
            else:
                suggestions = _suggest(code)
                candidates = [
                    item
                    for item in suggestions
                    if item.get("Classify") in {"AStock", "HKStock", "UsStock"}
                ]
                if not candidates:
                    failed.append({"input": code, "error": "未匹配到股票代码"})
                    continue
                target = candidates[0]
                secid = str(target.get("QuoteID") or "")
                matched = {
                    "code": target.get("Code"),
                    "name": target.get("Name"),
                    "quote_id": secid,
                    "classify": target.get("Classify"),
                    "security_type_name": target.get("SecurityTypeName"),
                }
            quote = _fetch_quote(secid, quote_type="stock")
            quotes.append({"input": code, "matched": matched, "quote": quote})
        except MarketDataError as exc:
            failed.append({"input": code, "error": str(exc)})
    return {
        "tool": "StockQuoteTool",
        "status": "success" if quotes else "failed",
        "data": {
            "fund_code": fund_code,
            "quotes": quotes,
            "failed": failed,
            "quote_count": len(quotes),
            "source": "eastmoney_fund_stock_codes+eastmoney_quote" if fund_code else "eastmoney_quote",
        },
    }


def _parse_news_date(value: Any, *, today: date | None = None) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    today = today or date.today()
    text = str(value).strip()
    if not text:
        return None
    if "今天" in text or "今日" in text:
        return today
    if "昨天" in text:
        return today - timedelta(days=1)
    if "前天" in text:
        return today - timedelta(days=2)

    cleaned = (
        text.replace("年", "-")
        .replace("月", "-")
        .replace("日", "")
        .replace("/", "-")
        .replace(".", "-")
    )
    cleaned = re.sub(r"\s+", " ", cleaned)
    candidates = [
        cleaned,
        cleaned.split(" ")[0],
    ]
    for candidate in candidates:
        for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(candidate, pattern).date()
            except ValueError:
                continue
        if re.fullmatch(r"\d{1,2}-\d{1,2}", candidate):
            try:
                return datetime.strptime(f"{today.year}-{candidate}", "%Y-%m-%d").date()
            except ValueError:
                continue
    return None


def _news_date_window(time_range: str | None, *, today: date | None = None) -> tuple[date, date] | None:
    today = today or date.today()
    normalized = (time_range or "").strip().lower()
    if normalized in {"", "unspecified", "all", "none"}:
        return None
    if normalized in {"today", "今日", "今天", "当日", "recent_1_day", "1d"}:
        return today, today
    if normalized in {"recent_3_days", "3d", "近3天", "近三天"}:
        return today - timedelta(days=2), today
    if normalized in {"recent_7_days", "7d", "week", "近7天", "近一周"}:
        return today - timedelta(days=6), today
    if normalized in {"recent_1_month", "1m", "month", "近1月", "近一个月"}:
        return today - timedelta(days=31), today
    return None


def _filter_news_items_by_date(
    items: list[dict[str, Any]],
    *,
    time_range: str | None,
    strict_time: bool,
    today: date | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    today = today or date.today()
    window = _news_date_window(time_range, today=today)
    if window is None:
        return items, {
            "enabled": False,
            "time_range": time_range or "unspecified",
            "strict_time": strict_time,
            "as_of_date": today.isoformat(),
        }

    start_date, end_date = window
    filtered: list[dict[str, Any]] = []
    excluded_count = 0
    unknown_date_count = 0
    for item in items:
        parsed = _parse_news_date(item.get("show_time"), today=today)
        enriched = {**item, "parsed_date": parsed.isoformat() if parsed else None}
        if parsed is None:
            unknown_date_count += 1
            if not strict_time:
                filtered.append(enriched)
            else:
                excluded_count += 1
            continue
        if start_date <= parsed <= end_date:
            filtered.append(enriched)
        else:
            excluded_count += 1

    return filtered, {
        "enabled": True,
        "time_range": time_range or "unspecified",
        "strict_time": strict_time,
        "as_of_date": today.isoformat(),
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "raw_count": len(items),
        "filtered_count": len(filtered),
        "excluded_count": excluded_count,
        "unknown_date_count": unknown_date_count,
    }


def news_search_tool(
    query: str,
    limit: int = 8,
    *,
    time_range: str | None = None,
    strict_time: bool = False,
) -> dict[str, Any]:
    keyword = query.strip()
    if not keyword:
        return _failed("NewsSearchTool", "缺少新闻关键词")
    try:
        param = json.dumps(
            {
                "uid": "",
                "keyword": keyword,
                "type": ["cmsArticleWebOld"],
                "client": "web",
                "clientType": "web",
                "clientVersion": "curr",
                "param": {
                    "cmsArticleWebOld": {
                        "pageSize": min(max(limit * 3, 1), 20) if time_range else min(max(limit, 1), 20),
                        "pageIndex": 1,
                        "preTag": "",
                        "postTag": "",
                    }
                },
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        payload = _jsonp_api(
            EASTMONEY_SEARCH_API_URL,
            {"cb": "jQuery_fund_manager_news", "param": param},
            f"https://so.eastmoney.com/news/s?{urlencode({'keyword': keyword})}",
        )
    except MarketDataError as exc:
        return _failed("NewsSearchTool", str(exc), keyword=keyword)

    if int(payload.get("code") or 0) != 0:
        return _failed(
            "NewsSearchTool",
            f"东方财富新闻搜索接口异常：{payload.get('msg') or payload.get('bizMsg') or payload.get('code')}",
            keyword=keyword,
        )
    result = payload.get("result") or {}
    rows = result.get("cmsArticleWebOld") or []
    if not isinstance(rows, list):
        return _failed("NewsSearchTool", "东方财富新闻搜索响应格式异常", keyword=keyword)

    raw_items = []
    for row in rows[: max(limit * 3, limit)]:
        title = str(row.get("title") or "")
        summary = str(row.get("content") or "")
        raw_items.append(
            {
                "title": title,
                "summary": summary,
                "show_time": row.get("date"),
                "media_name": row.get("mediaName"),
                "url": row.get("url"),
                "code": row.get("code"),
                "source": "eastmoney_news_search",
            }
        )
    items, date_filter = _filter_news_items_by_date(
        raw_items,
        time_range=time_range,
        strict_time=strict_time,
    )
    items = items[:limit]

    return _success(
        "NewsSearchTool",
        {
            "query": keyword,
            "items": items,
            "news_count": len(items),
            "raw_news_count": len(raw_items),
            "total_hits": int(payload.get("hitsTotal") or 0),
            "search_id": payload.get("searchId"),
            "source": "eastmoney_news_search",
            "date_filter": date_filter,
            "empty_reason": ""
            if items
            else (
                "东方财富新闻搜索返回结果均不在指定日期范围内"
                if raw_items and date_filter.get("enabled")
                else "东方财富新闻搜索未返回匹配结果"
            ),
        },
    )


def announcement_search_tool(
    fund_code: str,
    *,
    report_only: bool = False,
    limit: int = 8,
) -> dict[str, Any]:
    if not fund_code:
        return _failed("AnnouncementSearchTool", "缺少基金代码")
    try:
        items, total = eastmoney_provider.fetch_fund_announcements(
            fund_code,
            page=1,
            per_page=limit,
            announcement_type=3 if report_only else 0,
        )
    except MarketDataError as exc:
        return _failed("AnnouncementSearchTool", str(exc), fund_code=fund_code)
    return _success(
        "AnnouncementSearchTool",
        {
            "fund_code": fund_code,
            "total": total,
            "items": [
                {
                    "fund_code": item.fund_code,
                    "title": item.title,
                    "category": item.category,
                    "publish_date": item.publish_date.isoformat() if item.publish_date else None,
                    "detail_url": item.detail_url,
                    "pdf_url": item.pdf_url,
                    "announcement_id": item.announcement_id,
                    "source": item.source,
                }
                for item in items
            ],
        },
    )


def vector_search_tool(
    db: Session,
    *,
    query: str,
    fund_code: str | None = None,
    doc_types: list[str] | None = None,
    top_k: int = 6,
) -> dict[str, Any]:
    chunks, diagnostics = hybrid_search(
        db,
        query=query,
        fund_code=fund_code,
        doc_types=doc_types,
        top_k=top_k,
        return_diagnostics=True,
    )
    sources = [chunk.to_dict() for chunk in chunks]
    return _success(
        "VectorSearchTool",
        {
            "query": query,
            "fund_code": fund_code,
            "doc_types": doc_types or [],
            "sources": sources,
            "source_count": len(sources),
            "quality_metrics": diagnostics["quality"],
            "retrieval": {
                "mode": "hybrid",
                "advanced_mode": diagnostics["mode"],
                "candidate_source": diagnostics["candidate_source"],
                "query_expansion": diagnostics["query_expansion"],
                "rerank": diagnostics["rerank"],
                "pgvector": diagnostics["pgvector"],
                "candidate_count": diagnostics["candidate_count"],
                "scored_count": diagnostics["scored_count"],
                "embedding_model": diagnostics["embedding_model"],
                "embedding_dimension": diagnostics["embedding_dimension"],
            },
        },
    )


def portfolio_risk_tool(
    *,
    holding_result: dict[str, Any] | None = None,
    transaction_result: dict[str, Any] | None = None,
    fund_results: list[dict[str, Any]] | None = None,
    vector_result: dict[str, Any] | None = None,
    intent: str = "",
) -> dict[str, Any]:
    risk_flags: list[str] = []
    holding_data = (holding_result or {}).get("data") or {}
    holdings = holding_data.get("holdings") or []
    max_position = max((item.get("position_ratio") or 0 for item in holdings), default=0)
    if max_position > 0.4:
        risk_flags.append("单只基金仓位超过 40%，组合集中度较高")
    if len(holdings) == 1:
        risk_flags.append("组合仅包含一只基金，分散度较低")

    tx_data = (transaction_result or {}).get("data") or {}
    if tx_data.get("transaction_count", 0) == 0 and holdings:
        risk_flags.append("当前组合缺少交易记录明细，收益归因可能不完整")

    for result in fund_results or []:
        fund = result.get("data") if result.get("status") == "success" else None
        if result.get("status") != "success":
            error = result.get("error") or result.get("reason") or "基金数据查询失败"
            fund_code = result.get("fund_code") or ((result.get("data") or {}).get("fund_code")) or ""
            risk_flags.append(f"基金{fund_code}基础数据未取得：{error}，无法完成该基金的风险判断")
            continue
        if not fund:
            continue
        name = fund.get("fund_name") or fund.get("fund_code")
        if fund.get("sample_max_drawdown", 0) <= -0.2:
            risk_flags.append(f"{name} 历史样本最大回撤超过 20%，需要关注回撤承受能力")
        if fund.get("sample_volatility", 0) >= 0.02:
            risk_flags.append(f"{name} 样本日收益波动较高，短期净值波动可能明显")
        if fund.get("data_source") != "eastmoney":
            risk_flags.append(f"{name} 当前仍可能包含演示或待同步数据，正式分析前建议同步真实净值")

    vector_data = (vector_result or {}).get("data") or {}
    if vector_result and vector_data.get("source_count", 0) == 0:
        risk_flags.append("RAG 资料库未检索到足够来源，涉及公告/季报的问题需要先补充资料")

    if intent == "operation_request":
        risk_flags.append("V1 智能体不自动执行新增、删除、交易等写入操作，涉及数据修改请在对应表单中手动确认")

    if not risk_flags:
        risk_flags.append("当前未触发基础风险规则，但仍需结合最新公告、净值和个人风险承受能力复核")

    return _success(
        "PortfolioRiskTool",
        {
            "risk_flags": list(dict.fromkeys(risk_flags)),
            "basis": {
                "holding_count": len(holdings),
                "transaction_count": tx_data.get("transaction_count", 0),
                "fund_count": len(fund_results or []),
                "rag_source_count": vector_data.get("source_count", 0),
            },
        },
    )


def fund_estimate_tool(db: Session, fund_code: str, shares: float | None = None) -> dict[str, Any]:
    if not fund_code:
        return _failed("FundEstimateTool", "缺少基金代码")
    try:
        from ..estimation import estimate_fund_today

        return _success("FundEstimateTool", estimate_fund_today(db, fund_code, shares=shares))
    except MarketDataError as exc:
        return _failed("FundEstimateTool", str(exc), fund_code=fund_code)
    except Exception as exc:
        return _failed("FundEstimateTool", str(exc), fund_code=fund_code)


def daily_finance_summary_tool(
    limit_per_keyword: int = 3,
    *,
    time_range: str | None = "today",
    strict_time: bool = True,
) -> dict[str, Any]:
    try:
        from ..market_news_service import daily_finance_summary

        return _success(
            "DailyFinanceSummaryTool",
            daily_finance_summary(
                limit_per_keyword=limit_per_keyword,
                time_range=time_range,
                strict_time=strict_time,
            ),
        )
    except MarketDataError as exc:
        return _failed("DailyFinanceSummaryTool", str(exc))
    except Exception as exc:
        return _failed("DailyFinanceSummaryTool", str(exc))


def news_impact_tool(
    db: Session,
    user_id: str,
    *,
    portfolio_id: str | None = None,
    limit_per_holding: int = 4,
    time_range: str | None = None,
    strict_time: bool = False,
) -> dict[str, Any]:
    try:
        from ..market_news_service import news_impact_analysis

        return _success(
            "NewsImpactTool",
            news_impact_analysis(
                db,
                user_id,
                portfolio_id=portfolio_id,
                limit_per_holding=limit_per_holding,
                time_range=time_range,
                strict_time=strict_time,
            ),
        )
    except MarketDataError as exc:
        return _failed("NewsImpactTool", str(exc))
    except Exception as exc:
        return _failed("NewsImpactTool", str(exc))


def report_generate_tool(context: dict[str, Any]) -> dict[str, Any]:
    if not llm_client.enabled:
        return _failed(
            "ReportGenerateTool",
            llm_client.disabled_reason,
        )
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "你是多 Agent 基金研究系统的 Report Agent。"
                "你必须只基于输入的 Agent 工具结果和 RAG 来源生成回答，不能编造数据或来源。"
                "如果上下文包含 memory，你可以把短期会话记忆和长期用户记忆作为用户偏好/上下文参考，"
                "但不能把记忆内容当作事实行情或公告来源。"
                "如果 memory.errors 不为空，要明确说明记忆检索存在失败或不完整。"
                "如果资料不足，要明确说明不足。回答使用中文，结构清晰，面向普通基金投资者。"
                "禁止输出买入、卖出、清仓、保证收益、稳赚、必涨等直接投资建议或绝对化表述。"
                "涉及 RAG 结论时尽量标注来源编号，如 [1]。不要重复输出系统免责声明。"
                "如果 FundEstimateTool 返回 available=false 或工具失败，必须明确说明当日涨跌幅不可估算，"
                "不得用上一交易日行情或主观判断生成预测值。"
                "如果 NewsImpactTool 或 DailyFinanceSummaryTool 返回失败，必须明确说明新闻源调用失败，"
                "不得编造新闻摘要或新闻影响方向。"
                "如果 NewsImpactTool 返回 news_count=0 且 strict_time=true，必须明确说明指定日期范围内未检索到持仓相关新闻，"
                "不得使用旧新闻冒充今日新闻。"
                "如果 SectorTool 返回 related_funds、dedup_related_funds、raw_related_funds，"
                "默认用 related_funds 作为展示表格；raw_related_funds 只作为原始排序复核依据。"
                "如果原始榜单出现同一基金公司或 A/C 份额扎堆，需要在数据说明中解释这是排序口径导致，"
                "不能把分散展示列表表述为投资推荐。"
            ),
            (
                "user",
                "多 Agent 上下文 JSON：\n{context_json}\n\n"
                "请按以下结构输出：\n"
                "1. 结论摘要\n"
                "2. 数据依据\n"
                "3. RAG 来源依据（如有）\n"
                "4. 风险提示与需要复核的信息"
            ),
        ]
    )
    try:
        answer = llm_client.invoke_prompt(
            prompt,
            {"context_json": json_dumps(context)},
            temperature=0.2,
            max_tokens=min(2400, llm_client.max_tokens),
        )
    except LLMError as exc:
        return _failed("ReportGenerateTool", str(exc))
    return _success("ReportGenerateTool", {"answer": answer, "generator": llm_client.generator_name})


def compliance_check_tool(answer: str) -> dict[str, Any]:
    banned_terms = ["建议你买入", "建议你清仓", "一定会上涨", "稳赚", "保证收益", "最佳买点"]
    hits = [term for term in banned_terms if term in answer]
    revised = answer
    if DISCLAIMER not in revised:
        revised = f"{revised}\n\n{DISCLAIMER}"
    return _success(
        "ComplianceCheckTool",
        {
            "passed": not hits,
            "banned_terms": hits,
            "answer": revised,
            "disclaimer_added": DISCLAIMER not in answer,
        },
    )


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)
