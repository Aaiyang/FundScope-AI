from __future__ import annotations

import time
from typing import Any

from ..database import SessionLocal
from ..models import AgentStep, AgentTrace
from .state import compact, json_dumps


def record_step(
    trace_id: str,
    name: str,
    *,
    input_data: dict[str, Any] | None = None,
    output_data: dict[str, Any] | None = None,
    tool_name: str = "",
    started_at: float | None = None,
    error_message: str = "",
) -> None:
    """记录单个 LangGraph 节点 / Agent 步骤。"""

    latency_ms = int((time.perf_counter() - started_at) * 1000) if started_at else 0
    with SessionLocal() as db:
        db.add(
            AgentStep(
                trace_id=trace_id,
                step_name=name,
                input_data=json_dumps(compact(input_data or {})),
                output_data=json_dumps(compact(output_data or {})),
                tool_name=tool_name,
                latency_ms=latency_ms,
                error_message=error_message,
            )
        )
        db.commit()


def finalize_trace(
    trace_id: str,
    *,
    result: dict[str, Any] | None,
    status: str,
    latency_ms: int,
    error: str = "",
) -> None:
    """在 LangGraph 执行结束后更新 Trace 主记录。"""

    with SessionLocal() as db:
        trace = db.get(AgentTrace, trace_id)
        if trace:
            trace.intent = (result or {}).get("intent", "unknown")
            trace.final_answer = (result or {}).get("final", error)
            trace.status = status
            trace.latency_ms = latency_ms
            db.commit()
