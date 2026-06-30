from __future__ import annotations

import time

from ...tools.mcp_runtime import build_mcp_runtime
from ..state import AgentState, agent_output, append_unique, planned, with_agent_output
from ..tracing import record_step


def news_impact_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "NewsImpactAnalysisAgent"
    if not planned(state, agent_name):
        output = {"agent": agent_name, "status": "skipped", "reason": "Planner 未分配持仓新闻影响分析任务"}
        record_step(
            state["trace_id"],
            agent_name,
            input_data={"task_plan": state.get("task_plan", [])},
            output_data=output,
            started_at=started,
        )
        return {**state, "agent_outputs": with_agent_output(state, agent_name, output)}

    registry = build_mcp_runtime(user_id=state.get("user_id"))
    intent_result = state.get("intent_result", {}) or {}
    time_range = intent_result.get("time_range") or "unspecified"
    strict_time = time_range == "today"
    tools: list[str] = []

    holding_result = agent_output(state, "PortfolioAgent").get("holding_result")
    if not holding_result:
        holding_result = registry.invoke("HoldingTool")
        tools.append("HoldingTool")
    portfolio_id = (holding_result.get("data") or {}).get("portfolio", {}).get("id")

    news_impact_result = registry.invoke(
        "NewsImpactTool",
        portfolio_id=portfolio_id,
        time_range=time_range,
        strict_time=strict_time,
    )
    tools.append("NewsImpactTool")

    failures = []
    if holding_result.get("status") not in {"success", "skipped"}:
        failures.append(
            {
                "tool": holding_result.get("tool", "HoldingTool"),
                "error": holding_result.get("error") or holding_result.get("reason") or "持仓查询失败",
            }
        )
    if news_impact_result.get("status") not in {"success", "skipped"}:
        failures.append(
            {
                "tool": news_impact_result.get("tool", "NewsImpactTool"),
                "error": news_impact_result.get("error") or news_impact_result.get("reason") or "新闻影响分析失败",
            }
        )

    data = news_impact_result.get("data") or {}
    output = {
        "agent": agent_name,
        "status": "success" if not failures else "partial",
        "intent": state.get("intent", ""),
        "time_range": time_range,
        "strict_time": strict_time,
        "holding_result": holding_result,
        "news_impact_result": news_impact_result,
        "news_count": data.get("news_count", 0),
        "impacted_funds": data.get("impacted_funds", []),
        "top_news": data.get("top_news", []),
        "failures": failures,
        "tools": tools,
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={
            "intent": state.get("intent", ""),
            "message": state["message"],
            "time_range": time_range,
            "strict_time": strict_time,
        },
        output_data=output,
        tool_name=",".join(tools),
        started_at=started,
        error_message="；".join(item["error"] for item in failures if item.get("error")),
    )
    return {
        **state,
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
        "used_tools": append_unique(state.get("used_tools", []), *tools),
    }
