from __future__ import annotations

import time
from typing import Any

from langgraph.graph import END, StateGraph

from ..database import SessionLocal
from ..models import AgentTrace
from .nodes import (
    evaluation_monitor_node,
    fund_data_node,
    fund_estimate_node,
    intent_node,
    memory_node,
    memory_write_node,
    market_news_node,
    news_impact_node,
    planner_node,
    portfolio_node,
    rag_node,
    report_node,
    risk_node,
    scheduler_node,
)
from .state import AgentState
from .tracing import finalize_trace

try:
    from langgraph.checkpoint.memory import InMemorySaver
except Exception:  # pragma: no cover - 兼容不同 LangGraph 版本
    try:
        from langgraph.checkpoint.memory import MemorySaver as InMemorySaver  # type: ignore
    except Exception:
        InMemorySaver = None  # type: ignore


def _build_checkpointer() -> Any | None:
    if InMemorySaver is None:
        return None
    return InMemorySaver()


_NODE_AGENT_SEQUENCE = [
    ("scheduler", "SchedulerAgent"),
    ("fund_data", "FundDataAgent"),
    ("portfolio", "PortfolioAgent"),
    ("fund_estimate", "FundEstimateAgent"),
    ("market_news", "MarketNewsAgent"),
    ("news_impact", "NewsImpactAnalysisAgent"),
    ("rag", "RAGResearchAgent"),
    ("risk", "RiskAgent"),
    ("report", "ReportAgent"),
    ("evaluation_monitor", "EvaluationMonitorAgent"),
    ("memory_write", "MemoryWriteAgent"),
]
_NODE_INDEX = {node: index for index, (node, _) in enumerate(_NODE_AGENT_SEQUENCE)}
_ALWAYS_RUN_AGENTS = {"RiskAgent", "ReportAgent", "EvaluationMonitorAgent", "MemoryWriteAgent"}
_ROUTE_MAP = {node: node for node, _ in _NODE_AGENT_SEQUENCE}


def _next_planned_node(after_node: str):
    def route(state: AgentState) -> str:
        planned_agents = {item.get("agent") for item in state.get("task_plan", [])}
        start_index = 0 if after_node == "planner" else _NODE_INDEX[after_node] + 1
        for node, agent in _NODE_AGENT_SEQUENCE[start_index:]:
            if agent in planned_agents or agent in _ALWAYS_RUN_AGENTS:
                return node
        return "memory_write"

    return route


def build_graph() -> Any:
    """构建严格 LangGraph 工作流。

    这里是唯一的图编排入口：节点只处理局部状态更新，工具调用统一走
    MCP Tool Runtime，模型/Prompt/Embedding/Tool 均使用 LangChain 标准组件。
    """

    graph = StateGraph(AgentState)
    graph.add_node("memory", memory_node)
    graph.add_node("intent", intent_node)
    graph.add_node("planner", planner_node)
    graph.add_node("scheduler", scheduler_node)
    graph.add_node("fund_data", fund_data_node)
    graph.add_node("portfolio", portfolio_node)
    graph.add_node("fund_estimate", fund_estimate_node)
    graph.add_node("market_news", market_news_node)
    graph.add_node("news_impact", news_impact_node)
    graph.add_node("rag", rag_node)
    graph.add_node("risk", risk_node)
    graph.add_node("report", report_node)
    graph.add_node("evaluation_monitor", evaluation_monitor_node)
    graph.add_node("memory_write", memory_write_node)

    graph.set_entry_point("memory")
    graph.add_edge("memory", "intent")
    graph.add_edge("intent", "planner")
    graph.add_conditional_edges("planner", _next_planned_node("planner"), _ROUTE_MAP)
    for node, _agent in _NODE_AGENT_SEQUENCE:
        if node == "memory_write":
            continue
        graph.add_conditional_edges(node, _next_planned_node(node), _ROUTE_MAP)
    graph.add_edge("memory_write", END)
    checkpointer = _build_checkpointer()
    return graph.compile(checkpointer=checkpointer) if checkpointer else graph.compile()


agent_graph = build_graph()


def run_agent(user_id: str, session_id: str, message: str) -> dict[str, Any]:
    start = time.perf_counter()
    with SessionLocal() as db:
        trace = AgentTrace(user_id=user_id, session_id=session_id, user_query=message)
        db.add(trace)
        db.commit()
        db.refresh(trace)
        trace_id = trace.id

    try:
        result = agent_graph.invoke(
            {
                "user_id": user_id,
                "session_id": session_id,
                "message": message,
                "trace_id": trace_id,
                "started_at": start,
                "intent": "",
                "intent_result": {},
                "task_plan": [],
                "memory_context": {},
                "agent_outputs": {},
                "used_agents": [],
                "used_tools": [],
                "sources": [],
                "risk_flags": [],
                "final": "",
                "generator": "",
                "generator_error": "",
            },
            config={"configurable": {"thread_id": f"{user_id}:{session_id}"}},
        )
    except Exception as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        finalize_trace(trace_id, result=None, status="failed", latency_ms=latency_ms, error=str(exc))
        raise

    latency_ms = int((time.perf_counter() - start) * 1000)
    finalize_trace(trace_id, result=result, status="completed", latency_ms=latency_ms)

    return {
        "trace_id": trace_id,
        "session_id": session_id,
        "intent": result.get("intent"),
        "intent_result": result.get("intent_result", {}),
        "answer": result.get("final", ""),
        "used_agents": result.get("used_agents", []),
        "used_tools": result.get("used_tools", []),
        "task_plan": result.get("task_plan", []),
        "memory": result.get("memory_context", {}),
        "risk_flags": result.get("risk_flags", []),
        "sources": result.get("sources", []),
        "generator": result.get("generator", "unknown"),
        "generator_error": result.get("generator_error", ""),
        "latency_ms": latency_ms,
    }
