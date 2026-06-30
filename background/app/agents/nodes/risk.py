from __future__ import annotations

import time

from ...tools.mcp_runtime import build_mcp_runtime
from ..state import AgentState, agent_output, append_unique, with_agent_output
from ..tracing import record_step


def risk_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "RiskAgent"
    registry = build_mcp_runtime(user_id=state.get("user_id"))
    portfolio_output = agent_output(state, "PortfolioAgent")
    fund_output = agent_output(state, "FundDataAgent")
    rag_output = agent_output(state, "RAGResearchAgent")
    fund_estimate_output = agent_output(state, "FundEstimateAgent")
    market_news_output = agent_output(state, "MarketNewsAgent")
    news_impact_output = agent_output(state, "NewsImpactAnalysisAgent")
    risk_result = registry.invoke(
        "PortfolioRiskTool",
        holding_result=portfolio_output.get("holding_result"),
        transaction_result=portfolio_output.get("transaction_result"),
        fund_results=fund_output.get("fund_info_results", []),
        vector_result=rag_output.get("vector_result"),
        intent=state.get("intent", ""),
    )
    risk_flags = (risk_result.get("data") or {}).get("risk_flags", [])
    news_impact_data = (
        ((news_impact_output.get("news_impact_result") or {}).get("data") or {})
        or ((market_news_output.get("news_impact_result") or {}).get("data") or {})
    )
    risk_flags = append_unique(risk_flags, *(news_impact_data.get("risk_flags") or []))
    estimate_failures = fund_estimate_output.get("failures") or []
    if estimate_failures:
        risk_flags = append_unique(
            risk_flags,
            *[
                f"基金当日预估不可用或部分失败：{item.get('error') or item.get('tool') or '未知原因'}"
                for item in estimate_failures
            ],
        )
    if fund_estimate_output.get("status") == "empty" and state.get("intent") == "fund_estimation":
        risk_flags = append_unique(risk_flags, "未获得可用的基金当日预估结果，请以基金公司正式披露净值为准")

    output = {
        "agent": agent_name,
        "status": risk_result.get("status", "success"),
        "risk_result": risk_result,
        "risk_flags": risk_flags,
        "compliance_rules": [
            "不输出买入/卖出/清仓等直接交易指令",
            "不承诺收益，不使用稳赚、必涨等绝对化表述",
            "关键结论应基于工具数据或 RAG 来源",
            "最终输出必须包含金融风险免责声明",
        ],
        "tools": ["PortfolioRiskTool"],
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={"agent_outputs": state.get("agent_outputs", {})},
        output_data=output,
        tool_name="PortfolioRiskTool",
        started_at=started,
    )
    return {
        **state,
        "risk_flags": output["risk_flags"],
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
        "used_tools": append_unique(state.get("used_tools", []), "PortfolioRiskTool"),
    }
