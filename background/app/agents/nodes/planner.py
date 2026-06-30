from __future__ import annotations

import time
from typing import Any

from ..state import AgentState, append_unique, with_agent_output
from ..tracing import record_step


def planner_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    intent_result = state["intent_result"]
    task_plan: list[dict[str, Any]] = []
    step = 1

    def add(agent: str, action: str, reason: str) -> None:
        nonlocal step
        task_plan.append({"step": step, "agent": agent, "action": action, "reason": reason})
        step += 1

    if intent_result.get("need_market_data") or intent_result.get("fund_codes"):
        add("FundDataAgent", "query_fund_data", "需要基金基础信息、净值、指数、热门主题或股票行情")
    if intent_result.get("need_scheduler"):
        add("SchedulerAgent", "query_scheduler_status", "需要查看后台定时任务状态、运行记录或自动提醒状态")
    if intent_result.get("need_user_portfolio"):
        add("PortfolioAgent", "query_user_portfolio", "需要读取用户组合、持仓、交易和预估盈亏")
    if intent_result.get("need_fund_estimate"):
        add("FundEstimateAgent", "estimate_fund_daily_return", "需要在正式净值公布前估算基金或组合当日涨跌幅")
    if intent_result.get("intent") == "news_impact_analysis":
        add("NewsImpactAnalysisAgent", "analyze_holding_news_impact", "需要按用户持仓检索相关新闻并判断潜在影响")
    if intent_result.get("need_news") and intent_result.get("intent") != "news_impact_analysis":
        add("MarketNewsAgent", "analyze_market_news", "需要检索财经新闻、持仓相关新闻或生成每日摘要")
    if intent_result.get("need_rag"):
        add("RAGResearchAgent", "retrieve_documents", "需要公告、季报、年报或研究资料作为来源")
    add("RiskAgent", "generate_risk_flags", "所有金融问答都需要风险识别和合规提示")
    add("ReportAgent", "generate_final_report", "整合多 Agent 输出并调用大模型生成最终回答")

    output = {
        "agent": "PlannerAgent",
        "status": "success",
        "task_plan": task_plan,
        "planned_agents": [item["agent"] for item in task_plan],
    }
    record_step(
        state["trace_id"],
        "PlannerAgent",
        input_data={"intent_result": intent_result},
        output_data=output,
        started_at=started,
    )
    return {
        **state,
        "task_plan": task_plan,
        "agent_outputs": with_agent_output(state, "PlannerAgent", output),
        "used_agents": append_unique(state.get("used_agents", []), "PlannerAgent"),
    }
