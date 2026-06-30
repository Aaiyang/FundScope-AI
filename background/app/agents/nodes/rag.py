from __future__ import annotations

import time

from ...tools.mcp_runtime import build_mcp_runtime
from ..state import AgentState, append_unique, planned, with_agent_output
from ..tracing import record_step
from .parsing import rag_doc_types


def rag_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "RAGResearchAgent"
    if not planned(state, agent_name):
        output = {"agent": agent_name, "status": "skipped", "reason": "Planner 未分配 RAG 检索任务"}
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
    fund_code = fund_codes[0] if fund_codes else None
    doc_types = rag_doc_types(state["message"], intent_result.get("intent", ""))
    time_range = intent_result.get("time_range") or "unspecified"
    strict_time = time_range == "today"
    vector_result = registry.invoke(
        "VectorSearchTool",
        query=state["message"],
        fund_code=fund_code,
        doc_types=doc_types,
        top_k=6,
    )
    announcement_result = (
        registry.invoke("AnnouncementSearchTool", fund_code=fund_code, report_only=bool(doc_types), limit=6)
        if fund_code
        else {"tool": "AnnouncementSearchTool", "status": "skipped", "reason": "未识别到基金代码"}
    )
    news_result = (
        registry.invoke(
            "NewsSearchTool",
            query=state["message"],
            limit=8,
            time_range=time_range,
            strict_time=strict_time,
        )
        if intent_result.get("intent") == "news_impact_analysis"
        or any(keyword in state["message"] for keyword in ["新闻", "消息", "政策", "影响"])
        else {"tool": "NewsSearchTool", "status": "skipped", "reason": "Planner 未分配新闻检索任务"}
    )

    sources = (vector_result.get("data") or {}).get("sources") or []
    retrieval = (vector_result.get("data") or {}).get("retrieval") or {}
    quality_metrics = (vector_result.get("data") or {}).get("quality_metrics") or {}
    tools = ["VectorSearchTool"]
    if fund_code:
        tools.append("AnnouncementSearchTool")
    if news_result.get("status") != "skipped":
        tools.append("NewsSearchTool")
    output = {
        "agent": agent_name,
        "status": "success" if sources else "empty",
        "query": state["message"],
        "fund_code": fund_code,
        "doc_types": doc_types,
        "vector_result": vector_result,
        "announcement_result": announcement_result,
        "news_result": news_result,
        "sources": sources,
        "source_count": len(sources),
        "retrieval": retrieval,
        "quality_metrics": quality_metrics,
        "tools": tools,
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={"query": state["message"], "fund_code": fund_code, "doc_types": doc_types},
        output_data=output,
        tool_name=",".join(tools),
        started_at=started,
    )
    return {
        **state,
        "sources": sources,
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
        "used_tools": append_unique(state.get("used_tools", []), *tools),
    }
