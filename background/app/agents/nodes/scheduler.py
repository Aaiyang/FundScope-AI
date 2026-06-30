from __future__ import annotations

import time

from ...database import SessionLocal
from ...scheduler import background_scheduler, recent_job_runs
from ..state import AgentState, append_unique, planned, with_agent_output
from ..tracing import record_step


def scheduler_node(state: AgentState) -> AgentState:
    started = time.perf_counter()
    agent_name = "SchedulerAgent"
    if not planned(state, agent_name):
        output = {"agent": agent_name, "status": "skipped", "reason": "Planner 未分配任务调度查询"}
        record_step(
            state["trace_id"],
            agent_name,
            input_data={"task_plan": state.get("task_plan", [])},
            output_data=output,
            started_at=started,
        )
        return {**state, "agent_outputs": with_agent_output(state, agent_name, output)}

    with SessionLocal() as db:
        runs = recent_job_runs(db, limit=10)
    output = {
        "agent": agent_name,
        "status": "success",
        "scheduler_status": background_scheduler.status(),
        "recent_runs": runs,
        "tools": [],
        "notice": "SchedulerAgent 只查询后台任务状态和运行记录；任务实际执行由后台 scheduler service 负责。",
    }
    record_step(
        state["trace_id"],
        agent_name,
        input_data={"message": state.get("message", "")},
        output_data=output,
        started_at=started,
    )
    return {
        **state,
        "agent_outputs": with_agent_output(state, agent_name, output),
        "used_agents": append_unique(state.get("used_agents", []), agent_name),
    }
