from __future__ import annotations

import time

from ...tools.mcp_runtime import build_mcp_runtime
from ..state import AgentState, append_unique, planned, with_agent_output
from ..tracing import record_step
from .parsing import theme_period_from_time_range


def fund_data_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "FundDataAgent"
    if not planned(state, agent_name):
        output = {"agent": agent_name, "status": "skipped", "reason": "Planner 未分配基金数据任务"}
        record_step(
            state["trace_id"],
            agent_name,
            input_data={"task_plan": state.get("task_plan", [])},
            output_data=output,
            started_at=started,
        )
        return {**state, "agent_outputs": with_agent_output(state, agent_name, output)}

    registry = build_mcp_runtime(user_id=state.get("user_id"))
    intent_result = state.get("intent_result", {})
    fund_codes = intent_result.get("fund_codes", [])
    sector_keywords = intent_result.get("sector_keywords", [])
    stock_keywords = intent_result.get("stock_keywords", [])
    fund_info_results = []
    fund_nav_results = []
    market_index_results = []
    sector_results = []
    stock_quote_result = None
    want_fund_stock_quotes = any(
        keyword in state["message"] for keyword in ["重仓股", "持仓股", "前十大持仓", "股票行情"]
    )

    for fund_code in fund_codes:
        info_result = registry.invoke("FundInfoTool", fund_code=fund_code)
        nav_result = registry.invoke("FundNavTool", fund_code=fund_code)
        fund_info_results.append(info_result)
        fund_nav_results.append(nav_result)
        index_code = (info_result.get("data") or {}).get("index_code")
        if index_code:
            market_index_results.append(registry.invoke("MarketIndexTool", index_code=index_code))

    theme_period = theme_period_from_time_range(intent_result.get("time_range", ""))
    for keyword in sector_keywords:
        sector_results.append(registry.invoke("SectorTool", sector_name=keyword, period=theme_period))

    stock_fund_code = fund_codes[0] if want_fund_stock_quotes and fund_codes else None
    if stock_keywords or stock_fund_code:
        stock_quote_result = registry.invoke(
            "StockQuoteTool",
            stock_codes=stock_keywords or None,
            fund_code=stock_fund_code,
        )

    errors = [
        {"tool": result.get("tool"), "status": result.get("status"), "error": result.get("error")}
        for result in [*fund_info_results, *fund_nav_results, *market_index_results, *sector_results]
        if result.get("status") in {"failed", "empty"}
    ]
    if stock_quote_result and stock_quote_result.get("status") == "failed":
        errors.append(
            {
                "tool": stock_quote_result.get("tool"),
                "status": "failed",
                "error": stock_quote_result.get("error") or "股票行情查询失败",
            }
        )
    if not fund_codes and not sector_results and not stock_quote_result:
        errors.append({"error": "未识别到基金代码或可查询的主题/股票，FundDataAgent 未执行有效数据查询"})

    tools = []
    if fund_codes:
        tools.extend(["FundInfoTool", "FundNavTool"])
    if market_index_results:
        tools.append("MarketIndexTool")
    if sector_results:
        tools.append("SectorTool")
    if stock_quote_result:
        tools.append("StockQuoteTool")

    output = {
        "agent": agent_name,
        "status": "success" if (fund_info_results or sector_results or stock_quote_result) and not errors else "partial",
        "fund_codes": fund_codes,
        "sector_keywords": sector_keywords,
        "stock_keywords": stock_keywords,
        "fund_info_results": fund_info_results,
        "fund_nav_results": fund_nav_results,
        "market_index_results": market_index_results,
        "sector_results": sector_results,
        "stock_quote_result": stock_quote_result,
        "errors": errors,
        "tools": tools,
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={"fund_codes": fund_codes, "time_range": intent_result.get("time_range")},
        output_data=output,
        tool_name=",".join(tools),
        started_at=started,
    )
    return {
        **state,
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
        "used_tools": append_unique(state.get("used_tools", []), *output["tools"]),
    }
