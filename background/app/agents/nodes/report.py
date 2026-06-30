from __future__ import annotations

import time
from typing import Any

from ...tools.mcp_runtime import build_mcp_runtime
from ..state import AgentState, agent_output, append_unique, with_agent_output
from ..tracing import record_step


def _llm_failure_answer(reason: str) -> str:
    reason = reason.strip() or "未知错误"
    return (
        "多 Agent 工具链路已经完成，但大模型调用失败，系统未生成智能分析回答。\n\n"
        f"失败原因：{reason}\n\n"
        "请检查大模型服务地址、模型名称、API Key、网络连接或服务额度后重试。"
    )


def _report_context(state: AgentState) -> dict[str, Any]:
    return {
        "user_query": state["message"],
        "intent_result": state.get("intent_result", {}),
        "task_plan": state.get("task_plan", []),
        "memory": state.get("memory_context", {}),
        "scheduler": agent_output(state, "SchedulerAgent"),
        "fund_data": agent_output(state, "FundDataAgent"),
        "portfolio": agent_output(state, "PortfolioAgent"),
        "fund_estimate": agent_output(state, "FundEstimateAgent"),
        "market_news": agent_output(state, "MarketNewsAgent"),
        "news_impact": agent_output(state, "NewsImpactAnalysisAgent"),
        "rag_sources": state.get("sources", []),
        "risk": agent_output(state, "RiskAgent"),
    }


def report_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "ReportAgent"
    registry = build_mcp_runtime(user_id=state.get("user_id"))
    context = _report_context(state)
    report_result = registry.invoke("ReportGenerateTool", context=context)
    if report_result.get("status") == "success":
        raw_answer = (report_result.get("data") or {}).get("answer", "")
        generator = (report_result.get("data") or {}).get("generator", "unknown")
        generator_error = ""
    else:
        generator = "llm_unavailable"
        generator_error = report_result.get("error", "")
        if "LLM 未启用" not in generator_error and "FUND_LLM" not in generator_error:
            generator = "llm_error"
        raw_answer = _llm_failure_answer(generator_error)

    compliance_result = registry.invoke("ComplianceCheckTool", answer=raw_answer)
    final = (compliance_result.get("data") or {}).get("answer", raw_answer)

    output = {
        "agent": agent_name,
        "status": "success" if not generator_error else "llm_failed",
        "report_result": report_result,
        "compliance_result": compliance_result,
        "generator": generator,
        "generator_error": generator_error,
        "answer_preview": final[:600],
        "source_count": len(state.get("sources", [])),
        "risk_flag_count": len(state.get("risk_flags", [])),
        "tools": ["ReportGenerateTool", "ComplianceCheckTool"],
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data=context,
        output_data=output,
        tool_name="ReportGenerateTool,ComplianceCheckTool",
        started_at=started,
        error_message=generator_error,
    )
    return {
        **state,
        "final": final,
        "generator": generator,
        "generator_error": generator_error,
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
        "used_tools": append_unique(
            state.get("used_tools", []),
            "ReportGenerateTool",
            "ComplianceCheckTool",
        ),
    }
