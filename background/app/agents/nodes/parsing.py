from __future__ import annotations

import re
from typing import Any


def extract_fund_codes(message: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"(?<!\d)(\d{6})(?!\d)", message)))


def detect_time_range(message: str) -> str:
    if any(key in message for key in ["近三年", "3年", "三年"]):
        return "recent_3_years"
    if any(key in message for key in ["近一年", "1年", "一年", "今年"]):
        return "recent_1_year"
    if any(key in message for key in ["近6月", "近六个月", "近六月", "半年"]):
        return "recent_6_months"
    if any(key in message for key in ["近3月", "近三个月", "近三月", "季度"]):
        return "recent_3_months"
    if any(key in message for key in ["近1月", "近一个月", "近一月", "最近"]):
        return "recent_1_month"
    if any(key in message for key in ["今天", "今日", "当日"]):
        return "today"
    return "unspecified"


def theme_period_from_time_range(time_range: str) -> str | None:
    return {
        "today": "D",
        "recent_1_month": "M",
        "recent_3_months": "Q",
        "recent_1_year": "Y",
    }.get(time_range)


def extract_sector_keywords(message: str) -> list[str]:
    candidates = [
        "热门主题",
        "主题基金",
        "光模块",
        "F5G",
        "CPO",
        "通信设备",
        "HALO",
        "PCB",
        "元件",
        "存储芯片",
        "光通信",
        "电子",
        "光刻胶",
        "5G",
        "第三代半导体",
        "智能穿戴",
        "LED",
        "TMT",
        "消费电子",
        "AI眼镜",
        "液冷",
        "人工智能",
        "AI手机",
        "科技",
        "机器人",
        "创新药",
        "纳斯达克",
        "半导体",
        "光伏",
        "白酒",
        "医药",
        "新能源",
        "算力",
    ]
    found = [item for item in candidates if item.lower() in message.lower()]
    if not found and any(item in message for item in ["热门主题", "主题基金", "主题排行", "板块排行"]):
        found.append("热门主题")
    return list(dict.fromkeys(found))


def extract_stock_keywords(message: str) -> list[str]:
    if not any(keyword in message for keyword in ["股票", "个股", "重仓股", "行情", "涨幅", "跌幅"]):
        return []
    codes = re.findall(r"(?<!\d)([036]\d{5})(?!\d)", message)
    names = [
        name
        for name in ["贵州茅台", "宁德时代", "比亚迪", "腾讯控股", "美团"]
        if name in message
    ]
    return list(dict.fromkeys([*codes, *names]))


def rag_doc_types(message: str, intent: str) -> list[str]:
    if intent == "rag_report_query" or any(
        keyword in message for keyword in ["季报", "年报", "半年报", "公告", "报告", "财报"]
    ):
        return ["fund_periodic_report", "quarterly_report", "fund_announcement", "announcement"]
    return []


def classify_intent(message: str) -> dict[str, Any]:
    fund_codes = extract_fund_codes(message)
    lowered = message.lower()
    sector_keywords = extract_sector_keywords(message)
    stock_keywords = extract_stock_keywords(message)

    if any(keyword in message for keyword in ["定时任务", "调度", "自动任务", "任务运行", "任务状态", "自动提醒", "净值更新任务", "scheduler"]):
        intent = "scheduler_status"
    elif any(keyword in message for keyword in ["新增", "买入", "卖出", "删除", "修改", "记录一笔", "交易记录"]):
        intent = "operation_request"
    elif any(keyword in message for keyword in ["季报", "年报", "半年报", "财报", "公告", "基金经理", "后市", "持仓说明"]):
        intent = "rag_report_query"
    elif any(keyword in message for keyword in ["组合风险", "风险高不高", "集中", "回撤", "波动"]) or (
        "组合" in message and "风险" in message
    ):
        intent = "portfolio_risk_analysis"
    elif any(keyword in message for keyword in ["每日财经摘要", "财经摘要", "今日财经", "市场摘要", "财经早报", "财经日报"]):
        intent = "daily_market_summary"
    elif any(keyword in message for keyword in ["持仓新闻", "相关新闻", "影响我的基金", "影响我的持仓", "新闻影响"]):
        intent = "news_impact_analysis"
    elif any(keyword in message for keyword in ["新闻", "消息", "政策", "影响"]):
        intent = "news_impact_analysis"
    elif any(keyword in message for keyword in ["组合", "持仓", "资产", "收益", "盈亏", "仓位"]):
        intent = "portfolio_summary"
    elif any(keyword in message for keyword in ["生成", "报告", "分析报告", "诊断"]):
        intent = "report_generation"
    elif any(keyword in message for keyword in ["对比", "比较", "pk"]):
        intent = "fund_compare"
    elif any(keyword in message for keyword in ["今天", "今日", "当日", "预估", "估算", "大概涨", "大概跌"]):
        intent = "fund_estimation"
    elif sector_keywords or any(keyword in message for keyword in ["热门主题", "主题基金", "主题排行", "板块排行"]):
        intent = "market_theme_query"
    elif any(keyword in message for keyword in ["表现", "走势", "净值", "最近", "为什么跌", "为什么涨", "收益率"]):
        intent = "fund_performance_analysis"
    elif fund_codes or any(keyword in lowered for keyword in ["fund", "基金", "查一下"]):
        intent = "fund_basic_query"
    else:
        intent = "general_question"

    need_user_portfolio = intent in {
        "portfolio_summary",
        "portfolio_risk_analysis",
        "fund_estimation",
        "news_impact_analysis",
    }
    need_news = intent in {"news_impact_analysis", "daily_market_summary"}
    need_market_data = intent in {
        "fund_basic_query",
        "fund_performance_analysis",
        "fund_compare",
        "report_generation",
        "market_theme_query",
    } or bool(fund_codes) or bool(sector_keywords) or bool(stock_keywords)
    need_fund_estimate = intent == "fund_estimation"
    need_scheduler = intent == "scheduler_status"
    need_rag = intent in {"rag_report_query", "report_generation", "news_impact_analysis"} or any(
        keyword in message for keyword in ["为什么", "原因", "怎么看", "说了什么", "提示"]
    )

    return {
        "intent": intent,
        "fund_codes": fund_codes,
        "fund_names": [],
        "sector_keywords": sector_keywords,
        "stock_keywords": stock_keywords,
        "time_range": detect_time_range(message),
        "need_rag": need_rag,
        "need_market_data": need_market_data,
        "need_user_portfolio": need_user_portfolio,
        "need_news": need_news,
        "need_fund_estimate": need_fund_estimate,
        "need_scheduler": need_scheduler,
        "confidence": 0.86 if intent != "general_question" else 0.62,
    }
