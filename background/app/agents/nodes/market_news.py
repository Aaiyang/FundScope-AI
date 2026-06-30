from __future__ import annotations

import time

from ...tools.mcp_runtime import build_mcp_runtime
from ..state import AgentState, append_unique, planned, with_agent_output
from ..tracing import record_step


def market_news_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "MarketNewsAgent"
    if not planned(state, agent_name):
        output = {"agent": agent_name, "status": "skipped", "reason": "Planner 未分配新闻分析任务"}
        record_step(
            state["trace_id"],
            agent_name,
            input_data={"task_plan": state.get("task_plan", [])},
            output_data=output,
            started_at=started,
        )
        return {**state, "agent_outputs": with_agent_output(state, agent_name, output)}

    registry = build_mcp_runtime(user_id=state.get("user_id"))
    intent = state.get("intent", "")
    intent_result = state.get("intent_result", {}) or {}
    time_range = intent_result.get("time_range") or "unspecified"
    strict_time = time_range == "today"
    tools: list[str] = []
    daily_summary_result = None
    direct_news_result = None

    if intent == "daily_market_summary":
        daily_summary_result = registry.invoke(
            "DailyFinanceSummaryTool",
            limit_per_keyword=3,
            time_range=time_range if time_range != "unspecified" else "today",
            strict_time=True,
        )
        tools.append("DailyFinanceSummaryTool")
    if intent == "daily_market_summary" and "新闻" in state["message"]:
        effective_time_range = time_range if time_range != "unspecified" else "today"
        direct_news_result = registry.invoke(
            "NewsSearchTool",
            query=state["message"],
            limit=8,
            time_range=effective_time_range,
            strict_time=effective_time_range == "today",
        )
        tools.append("NewsSearchTool")

    failures = [
        {
            "tool": result.get("tool"),
            "error": result.get("error") or result.get("reason"),
        }
        for result in [daily_summary_result, direct_news_result]
        if result and result.get("status") not in {"success", "skipped"}
    ]
    output = {
        "agent": agent_name,
        "status": "success" if tools and not failures else ("partial" if tools else "empty"),
        "intent": intent,
        "time_range": time_range,
        "strict_time": strict_time,
        "daily_summary_result": daily_summary_result,
        "direct_news_result": direct_news_result,
        "failures": failures,
        "tools": tools,
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={"intent": intent, "message": state["message"]},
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
