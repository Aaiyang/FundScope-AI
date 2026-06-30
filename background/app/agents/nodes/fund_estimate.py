from __future__ import annotations

import time
from numbers import Number
from typing import Any

from ...tools.mcp_runtime import build_mcp_runtime
from ..state import AgentState, agent_output, append_unique, planned, with_agent_output
from ..tracing import record_step


def _portfolio_estimate_from_holdings(registry: Any, holding_result: dict[str, Any]) -> dict[str, Any] | None:
    data = holding_result.get("data") or {}
    portfolio = data.get("portfolio") or {}
    holdings = data.get("holdings") or []
    if not holdings:
        return None

    estimates = []
    total_estimated_profit = 0.0
    has_profit = False
    for item in holdings:
        fund_code = item.get("fund_code")
        if not fund_code:
            continue
        result = registry.invoke("FundEstimateTool", fund_code=fund_code, shares=item.get("shares"))
        estimates.append(result)
        estimated_profit = (result.get("data") or {}).get("estimated_profit")
        if isinstance(estimated_profit, Number):
            total_estimated_profit += float(estimated_profit)
            has_profit = True

    if not estimates:
        return None
    first_data = (estimates[0].get("data") or {}) if estimates else {}
    return {
        "tool": "FundEstimateTool",
        "status": "success" if any(item.get("status") == "success" for item in estimates) else "failed",
        "data": {
            "portfolio_id": portfolio.get("id"),
            "portfolio_name": portfolio.get("name"),
            "estimate_date": first_data.get("estimate_date"),
            "daily_return_date": first_data.get("daily_return_date"),
            "estimated_profit": round(total_estimated_profit, 2) if has_profit else None,
            "fund_estimates": estimates,
        },
    }


def fund_estimate_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "FundEstimateAgent"
    if not planned(state, agent_name):
        output = {"agent": agent_name, "status": "skipped", "reason": "Planner 未分配基金涨跌幅预估任务"}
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
    fund_codes = intent_result.get("fund_codes", []) or []
    portfolio_output = agent_output(state, "PortfolioAgent")
    holding_result = portfolio_output.get("holding_result")
    tools: list[str] = []

    if not holding_result and intent_result.get("need_user_portfolio"):
        holding_result = registry.invoke("HoldingTool")
        tools.append("HoldingTool")

    fund_estimate_results = []
    for fund_code in fund_codes:
        fund_estimate_results.append(registry.invoke("FundEstimateTool", fund_code=fund_code))
    if fund_estimate_results:
        tools.append("FundEstimateTool")

    portfolio_estimate_result = None
    if holding_result:
        portfolio_estimate_result = _portfolio_estimate_from_holdings(registry, holding_result)
        if portfolio_estimate_result:
            tools.append("FundEstimateTool")

    failures = []
    for result in [*fund_estimate_results, portfolio_estimate_result]:
        if result and result.get("status") not in {"success", "skipped"}:
            failures.append(
                {
                    "tool": result.get("tool"),
                    "error": result.get("error") or result.get("reason") or "预估不可用",
                }
            )

    has_result = bool(fund_estimate_results or portfolio_estimate_result)
    output = {
        "agent": agent_name,
        "status": "success" if has_result and not failures else ("partial" if has_result else "empty"),
        "fund_codes": fund_codes,
        "fund_estimate_results": fund_estimate_results,
        "portfolio_estimate_result": portfolio_estimate_result,
        "failures": failures,
        "tools": list(dict.fromkeys(tools)),
        "notice": "基金涨跌幅预估必须基于当日行情或正式净值；不可用时不得使用上一交易日行情替代。",
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={"fund_codes": fund_codes, "intent": state.get("intent", "")},
        output_data=output,
        tool_name=",".join(output["tools"]),
        started_at=started,
        error_message="；".join(item["error"] for item in failures if item.get("error")),
    )
    return {
        **state,
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
        "used_tools": append_unique(state.get("used_tools", []), *output["tools"]),
    }
