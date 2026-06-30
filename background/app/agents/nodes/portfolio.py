from __future__ import annotations

import time

from ...tools.mcp_runtime import build_mcp_runtime
from ..state import AgentState, append_unique, planned, with_agent_output
from ..tracing import record_step


def portfolio_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "PortfolioAgent"
    if not planned(state, agent_name):
        output = {"agent": agent_name, "status": "skipped", "reason": "Planner 未分配组合分析任务"}
        record_step(
            state["trace_id"],
            agent_name,
            input_data={"task_plan": state.get("task_plan", [])},
            output_data=output,
            started_at=started,
        )
        return {**state, "agent_outputs": with_agent_output(state, agent_name, output)}

    registry = build_mcp_runtime(user_id=state.get("user_id"))
    holding_result = registry.invoke("HoldingTool")
    portfolio_id = (holding_result.get("data") or {}).get("portfolio", {}).get("id")
    transaction_result = registry.invoke("TransactionTool", portfolio_id=portfolio_id)

    status = "success" if holding_result.get("status") == "success" else "empty"
    error = holding_result.get("error", "")
    tools = ["HoldingTool", "TransactionTool"]

    output = {
        "agent": agent_name,
        "status": status,
        "holding_result": holding_result,
        "transaction_result": transaction_result,
        "error": error,
        "tools": tools,
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={"user_id": state["user_id"]},
        output_data=output,
        tool_name=",".join(tools),
        started_at=started,
        error_message=error,
    )
    return {
        **state,
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
        "used_tools": append_unique(state.get("used_tools", []), *output["tools"]),
    }
