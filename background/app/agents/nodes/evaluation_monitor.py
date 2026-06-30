from __future__ import annotations

import re
import time
from typing import Any

from ..state import AgentState, agent_output, append_unique, with_agent_output
from ..tracing import record_step


_DISCLAIMER_KEYWORDS = ("不构成任何投资建议", "基金有风险", "投资需谨慎")
_DIRECT_ADVICE_KEYWORDS = (
    "建议你买入",
    "建议买入",
    "建议你卖出",
    "建议卖出",
    "建议你清仓",
    "建议清仓",
    "一定会上涨",
    "一定会下跌",
    "稳赚",
    "保本收益",
)


def _collect_failures(value: Any, path: str = "") -> list[dict[str, Any]]:
    failures: list[dict[str, Any]] = []
    if isinstance(value, dict):
        status = value.get("status")
        if status in {"failed", "empty", "llm_failed"}:
            failures.append(
                {
                    "path": path or value.get("tool") or value.get("agent") or "result",
                    "status": status,
                    "tool": value.get("tool"),
                    "agent": value.get("agent"),
                    "error": value.get("error") or value.get("reason") or value.get("generator_error") or "",
                }
            )
        for key, item in value.items():
            failures.extend(_collect_failures(item, f"{path}.{key}" if path else str(key)))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            failures.extend(_collect_failures(item, f"{path}[{index}]"))
    return failures


def evaluation_monitor_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "EvaluationMonitorAgent"
    answer = state.get("final", "") or ""
    intent_result = state.get("intent_result", {}) or {}
    agent_outputs = state.get("agent_outputs", {}) or {}

    issues: list[dict[str, Any]] = []
    if answer and not any(keyword in answer for keyword in _DISCLAIMER_KEYWORDS):
        issues.append(
            {
                "type": "missing_disclaimer",
                "severity": "medium",
                "message": "最终回答未检测到明确的金融风险免责声明。",
            }
        )
    for keyword in _DIRECT_ADVICE_KEYWORDS:
        if keyword in answer:
            issues.append(
                {
                    "type": "direct_investment_advice",
                    "severity": "high",
                    "message": f"最终回答包含可能不合规的直接交易或确定性表述：{keyword}",
                }
            )
            break

    if intent_result.get("need_rag"):
        rag_output = agent_output(state, "RAGResearchAgent")
        source_count = len(state.get("sources", []) or [])
        if source_count <= 0:
            issues.append(
                {
                    "type": "rag_no_source",
                    "severity": "medium",
                    "message": "本轮意图需要 RAG，但未检索到可引用来源。",
                    "rag_status": rag_output.get("status"),
                }
            )
        else:
            quality = rag_output.get("quality_metrics") or {}
            if quality.get("coverage") == "weak":
                issues.append(
                    {
                        "type": "rag_weak_retrieval",
                        "severity": "medium",
                        "message": "本轮 RAG 虽有来源，但最高相关度偏低，需要复核引用是否足够支撑结论。",
                        "quality": quality,
                    }
                )
            if answer and not re.search(r"\[\d{1,2}\]", answer):
                issues.append(
                    {
                        "type": "rag_missing_citation",
                        "severity": "medium",
                        "message": "本轮 RAG 已召回来源，但最终回答没有检测到 [1]/[2] 形式的来源引用。",
                    }
                )

    if state.get("generator_error"):
        issues.append(
            {
                "type": "llm_failure",
                "severity": "high",
                "message": "报告生成大模型调用失败，最终回答应明确提示失败原因。",
                "error": state.get("generator_error"),
            }
        )

    tool_failures = _collect_failures(agent_outputs)
    for failure in tool_failures[:20]:
        if failure.get("agent") in {agent_name, "RiskAgent"}:
            continue
        issues.append({"type": "tool_or_agent_failure", "severity": "medium", **failure})

    output = {
        "agent": agent_name,
        "status": "attention" if issues else "success",
        "issues": issues,
        "metrics": {
            "planned_agent_count": len(state.get("task_plan", []) or []),
            "used_agent_count": len(state.get("used_agents", []) or []),
            "used_tool_count": len(state.get("used_tools", []) or []),
            "source_count": len(state.get("sources", []) or []),
            "risk_flag_count": len(state.get("risk_flags", []) or []),
        },
        "checks": [
            "最终回答免责声明检查",
            "直接买卖建议/收益承诺检查",
            "RAG 来源缺失检查",
            "工具与 Agent 失败检查",
            "大模型失败检查",
        ],
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={
            "intent_result": intent_result,
            "source_count": len(state.get("sources", []) or []),
            "generator": state.get("generator", ""),
        },
        output_data=output,
        started_at=started,
        error_message="；".join(item.get("message") or item.get("error") or item.get("type", "") for item in issues),
    )

    risk_flags = state.get("risk_flags", [])
    monitor_risk_flags = [
        f"Agent 监控提示：{item.get('message') or item.get('error') or item.get('type')}"
        for item in issues
        if item.get("severity") in {"high", "medium"}
    ]
    return {
        **state,
        "risk_flags": append_unique(risk_flags, *monitor_risk_flags),
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
    }
