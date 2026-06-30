from __future__ import annotations

import json
from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    """LangGraph 在各 Agent 节点之间传递的唯一状态对象。"""

    user_id: str
    username: str
    session_id: str
    message: str
    input: str
    trace_id: str
    started_at: float
    intent: str
    intent_result: dict[str, Any]
    memory_context: dict[str, Any]
    task_plan: list[dict[str, Any]]
    agent_outputs: dict[str, Any]
    used_agents: list[str]
    used_tools: list[str]
    sources: list[dict[str, Any]]
    risk_flags: list[str]
    final: str
    generator: str
    generator_error: str
    latency_ms: int


AGENT_ORDER = [
    "MemoryAgent",
    "IntentRecognitionAgent",
    "PlannerAgent",
    "SchedulerAgent",
    "FundDataAgent",
    "PortfolioAgent",
    "FundEstimateAgent",
    "MarketNewsAgent",
    "NewsImpactAnalysisAgent",
    "RAGResearchAgent",
    "RiskAgent",
    "ReportAgent",
    "EvaluationMonitorAgent",
    "MemoryWriteAgent",
]


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def compact(value: Any, limit: int = 12000) -> Any:
    text = json_dumps(value)
    if len(text) <= limit:
        return value
    return {"truncated": True, "preview": text[:limit] + "……"}


def planned(state: AgentState, agent_name: str) -> bool:
    return any(item.get("agent") == agent_name for item in state.get("task_plan", []))


def append_unique(values: list[str], *items: str) -> list[str]:
    result = list(values)
    for item in items:
        if item and item not in result:
            result.append(item)
    return result


def agent_output(state: AgentState, name: str) -> dict[str, Any]:
    return state.get("agent_outputs", {}).get(name, {})


def with_agent_output(state: AgentState, agent_name: str, output: dict[str, Any]) -> dict[str, Any]:
    return {**state.get("agent_outputs", {}), agent_name: output}
