from __future__ import annotations

import time
from typing import Any

from langgraph.graph import END, StateGraph
from sqlalchemy import select

from ..database import SessionLocal
from ..models import AgentTrace, User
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
except Exception:  # pragma: no cover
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


def _message_from_state(state: AgentState) -> str:
    message = (state.get("message") or state.get("input") or "").strip()
    if not message:
        raise RuntimeError(
            "LangGraph Studio 输入缺少 message。请在 Input JSON 中传入："
            '{"message":"分析一下005827","username":"demo","session_id":"studio"}'
        )
    return message


def _resolve_user_id(db: Any, state: AgentState) -> str:
    user_id = (state.get("user_id") or "").strip()
    if user_id:
        user = db.get(User, user_id)
        if not user:
            raise RuntimeError(f"LangGraph Studio 输入的 user_id 不存在：{user_id}")
        return user_id

    username = (state.get("username") or "demo").strip()
    user = db.scalar(select(User).where(User.username == username).limit(1))
    if not user:
        raise RuntimeError(
            f"LangGraph Studio 未找到用户 {username}。"
            "请先启动一次后端完成 seed，或在 Input JSON 中传入真实 user_id。"
        )
    return user.id


def bootstrap_node(state: AgentState) -> AgentState:
    """LangGraph Studio 专用入口。

    直接暴露业务 agent_graph 时需要手填 trace_id；这个节点会自动创建 Trace，
    因而 Studio 中只需要输入 message / username / session_id。
    """

    started_at = state.get("started_at") or time.perf_counter()
    message = _message_from_state(state)
    session_id = (state.get("session_id") or "studio").strip()

    with SessionLocal() as db:
        user_id = _resolve_user_id(db, state)
        trace_id = state.get("trace_id")
        trace = db.get(AgentTrace, trace_id) if trace_id else None
        if trace is None:
            trace = AgentTrace(user_id=user_id, session_id=session_id, user_query=message)
            db.add(trace)
            db.commit()
            db.refresh(trace)

    return {
        **state,
        "user_id": user_id,
        "session_id": session_id,
        "message": message,
        "trace_id": trace.id,
        "started_at": started_at,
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
    }


def finalize_node(state: AgentState) -> AgentState:
    started_at = state.get("started_at") or time.perf_counter()
    latency_ms = int((time.perf_counter() - started_at) * 1000)
    finalize_trace(
        state["trace_id"],
        result=state,
        status="completed",
        latency_ms=latency_ms,
    )
    return {
        **state,
        "latency_ms": latency_ms,
    }


def build_studio_graph() -> Any:
    graph = StateGraph(AgentState)
    graph.add_node("bootstrap", bootstrap_node)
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
    graph.add_node("finalize", finalize_node)

    graph.set_entry_point("bootstrap")
    graph.add_edge("bootstrap", "memory")
    graph.add_edge("memory", "intent")
    graph.add_edge("intent", "planner")
    graph.add_conditional_edges("planner", _next_planned_node("planner"), _ROUTE_MAP)
    for node, _agent in _NODE_AGENT_SEQUENCE:
        if node == "memory_write":
            continue
        graph.add_conditional_edges(node, _next_planned_node(node), _ROUTE_MAP)
    graph.add_edge("memory_write", "finalize")
    graph.add_edge("finalize", END)
    checkpointer = _build_checkpointer()
    return graph.compile(checkpointer=checkpointer) if checkpointer else graph.compile()


studio_agent_graph = build_studio_graph()


__all__ = ["build_studio_graph", "studio_agent_graph"]
