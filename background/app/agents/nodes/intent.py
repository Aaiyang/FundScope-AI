from __future__ import annotations

import time

from ..state import AgentState, append_unique, with_agent_output
from ..tracing import record_step
from .parsing import classify_intent


def _should_use_memory_fund_code(message: str) -> bool:
    return any(
        keyword in message
        for keyword in ["它", "这个", "这只", "刚才", "上面", "继续", "前面", "上一只", "刚刚"]
    )


def intent_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    intent_result = classify_intent(state["message"])
    memory_context = state.get("memory_context", {}) or {}
    memory_fund_codes = memory_context.get("recent_fund_codes") or []
    if not intent_result.get("fund_codes") and memory_fund_codes and _should_use_memory_fund_code(state["message"]):
        intent_result = {
            **intent_result,
            "fund_codes": [memory_fund_codes[0]],
            "need_market_data": True,
            "resolved_from_memory": True,
            "memory_resolution": {
                "field": "fund_codes",
                "value": memory_fund_codes[0],
                "reason": "用户问题包含指代词，使用同一 session 最近基金代码补全。",
            },
        }
    output = {
        "agent": "IntentRecognitionAgent",
        "status": "success",
        **intent_result,
    }
    record_step(
        state["trace_id"],
        "IntentRecognitionAgent",
        input_data={"message": state["message"]},
        output_data=output,
        started_at=started,
    )
    return {
        **state,
        "intent": intent_result["intent"],
        "intent_result": intent_result,
        "agent_outputs": with_agent_output(state, "IntentRecognitionAgent", output),
        "used_agents": append_unique(state.get("used_agents", []), "IntentRecognitionAgent"),
    }
