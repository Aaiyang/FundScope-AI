from __future__ import annotations

import time

from ...database import SessionLocal
from ..memory import build_memory_context, save_long_term_memories
from ..state import AgentState, append_unique, with_agent_output
from ..tracing import record_step


def memory_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "MemoryAgent"
    with SessionLocal() as db:
        memory_context = build_memory_context(
            db,
            user_id=state["user_id"],
            session_id=state["session_id"],
            message=state["message"],
            current_trace_id=state.get("trace_id"),
        )
    output = {
        "agent": agent_name,
        "status": memory_context.get("status", "success"),
        "short_term_count": len(memory_context.get("short_term", [])),
        "long_term_count": len(memory_context.get("long_term", [])),
        "recent_fund_codes": memory_context.get("recent_fund_codes", []),
        "errors": memory_context.get("errors", []),
        "memory_context": memory_context,
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={"session_id": state["session_id"], "message": state["message"]},
        output_data=output,
        started_at=started,
        error_message="；".join(memory_context.get("errors", [])),
    )
    return {
        **state,
        "memory_context": memory_context,
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
    }


def memory_write_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "MemoryWriteAgent"
    with SessionLocal() as db:
        result = save_long_term_memories(db, user_id=state["user_id"], state=state)
    output = {
        "agent": agent_name,
        **result,
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={
            "message": state.get("message"),
            "intent_result": state.get("intent_result", {}),
        },
        output_data=output,
        started_at=started,
        error_message="；".join(result.get("errors", [])),
    )
    return {
        **state,
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
    }
