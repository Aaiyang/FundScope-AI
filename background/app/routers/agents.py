from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents import run_agent
from ..agents.state import AGENT_ORDER
from ..dependencies import get_current_user, get_db
from ..models import AgentFeedback, AgentStep, AgentTrace, User, UserMemory
from ..rag.embeddings import EmbeddingError
from ..schemas import AgentChatRequest, FeedbackCreate
from ..tools import mcp_tools_list


router = APIRouter(prefix="/agent", tags=["agent"])


def _loads_json(value: str | None) -> dict:
    try:
        parsed = json.loads(value or "{}")
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


@router.post("/chat")
def agent_chat(
    payload: AgentChatRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        return run_agent(current_user.id, payload.session_id, payload.message)
    except EmbeddingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except RuntimeError as exc:
        if "LangChain Core 未安装" in str(exc):
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        raise


@router.get("/tools")
def list_agent_tools(current_user: User = Depends(get_current_user)):
    return mcp_tools_list(user_id=current_user.id)


@router.get("/memories")
def list_memories(
    memory_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    statement = select(UserMemory).where(UserMemory.user_id == current_user.id)
    if memory_type:
        statement = statement.where(UserMemory.memory_type == memory_type)
    rows = db.scalars(statement.order_by(UserMemory.updated_at.desc()).limit(limit))
    return [
        {
            "id": item.id,
            "memory_type": item.memory_type,
            "content": item.content,
            "source": item.source,
            "importance": item.importance,
            "metadata": _loads_json(item.metadata_json),
            "embedding_model": item.embedding_model,
            "has_embedding": bool(item.embedding),
            "created_at": item.created_at,
            "updated_at": item.updated_at,
        }
        for item in rows
    ]


@router.delete("/memories/{memory_id}")
def delete_memory(
    memory_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.scalar(
        select(UserMemory).where(
            UserMemory.id == memory_id,
            UserMemory.user_id == current_user.id,
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="记忆不存在")
    db.delete(item)
    db.commit()
    return {"status": "deleted", "id": memory_id}


@router.get("/traces")
def list_traces(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    traces = db.scalars(
        select(AgentTrace)
        .where(AgentTrace.user_id == current_user.id)
        .order_by(AgentTrace.created_at.desc())
        .limit(limit)
    )
    return [
        {
            "trace_id": item.id,
            "session_id": item.session_id,
            "user_query": item.user_query,
            "intent": item.intent,
            "status": item.status,
            "latency_ms": item.latency_ms,
            "created_at": item.created_at,
        }
        for item in traces
    ]


@router.get("/traces/{trace_id}")
def get_trace(
    trace_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trace = db.scalar(
        select(AgentTrace).where(
            AgentTrace.id == trace_id,
            AgentTrace.user_id == current_user.id,
        )
    )
    if not trace:
        raise HTTPException(status_code=404, detail="Trace 不存在")
    steps = db.scalars(
        select(AgentStep).where(AgentStep.trace_id == trace_id).order_by(AgentStep.created_at)
    )
    step_items = list(steps)
    feedback_items = list(
        db.scalars(
            select(AgentFeedback)
            .where(AgentFeedback.trace_id == trace_id, AgentFeedback.user_id == current_user.id)
            .order_by(AgentFeedback.created_at.desc())
        )
    )
    used_agents = [
        item.step_name
        for item in step_items
        if _loads_json(item.output_data).get("status") != "skipped"
    ]
    used_tools = [
        item.tool_name
        for item in step_items
        if item.tool_name
    ]
    sources = []
    for item in step_items:
        output = _loads_json(item.output_data)
        if item.step_name == "RAGResearchAgent":
            sources = output.get("sources") or []
    return {
        "trace_id": trace.id,
        "user_query": trace.user_query,
        "intent": trace.intent,
        "status": trace.status,
        "latency_ms": trace.latency_ms,
        "used_agents": used_agents,
        "used_tools": used_tools,
        "source_count": len(sources),
        "steps": [
            {
                "node": item.step_name,
                "input": _loads_json(item.input_data),
                "output": _loads_json(item.output_data),
                "tool_name": item.tool_name,
                "latency_ms": item.latency_ms,
                "error_message": item.error_message,
            }
            for item in step_items
        ],
        "final_answer": trace.final_answer,
        "feedback": [
            {
                "id": item.id,
                "rating": item.rating,
                "feedback_type": item.feedback_type,
                "comment": item.comment,
                "created_at": item.created_at,
            }
            for item in feedback_items
        ],
    }


@router.get("/monitor/summary")
def agent_monitor_summary(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    traces = list(
        db.scalars(
            select(AgentTrace)
            .where(AgentTrace.user_id == current_user.id)
            .order_by(AgentTrace.created_at.desc())
            .limit(limit)
        )
    )
    trace_ids = [item.id for item in traces]
    steps = []
    if trace_ids:
        steps = list(db.scalars(select(AgentStep).where(AgentStep.trace_id.in_(trace_ids))))

    feedback_items = []
    if trace_ids:
        feedback_items = list(db.scalars(select(AgentFeedback).where(AgentFeedback.trace_id.in_(trace_ids))))

    agent_counts: dict[str, int] = {}
    tool_counts: dict[str, int] = {}
    failure_items = []
    report_llm_failed_count = 0
    rag_no_source_count = 0
    monitor_attention_count = 0

    for step in steps:
        output = _loads_json(step.output_data)
        if output.get("status") != "skipped":
            agent_counts[step.step_name] = agent_counts.get(step.step_name, 0) + 1
        for tool_name in [item.strip() for item in (step.tool_name or "").split(",") if item.strip()]:
            tool_counts[tool_name] = tool_counts.get(tool_name, 0) + 1
        failed = bool(step.error_message) or output.get("status") in {"failed", "empty", "llm_failed", "attention"}
        if failed:
            failure_items.append(
                {
                    "trace_id": step.trace_id,
                    "agent": step.step_name,
                    "status": output.get("status"),
                    "error_message": step.error_message,
                }
            )
        if step.step_name == "ReportAgent" and output.get("status") == "llm_failed":
            report_llm_failed_count += 1
        if step.step_name == "RAGResearchAgent" and output.get("status") == "empty":
            rag_no_source_count += 1
        if step.step_name == "EvaluationMonitorAgent" and output.get("status") == "attention":
            monitor_attention_count += 1

    completed = [item for item in traces if item.status == "completed"]
    failed_traces = [item for item in traces if item.status == "failed"]
    avg_latency_ms = round(
        sum(item.latency_ms or 0 for item in traces) / len(traces),
        2,
    ) if traces else 0
    avg_rating = round(
        sum(item.rating for item in feedback_items) / len(feedback_items),
        2,
    ) if feedback_items else None
    return {
        "trace_count": len(traces),
        "completed_count": len(completed),
        "failed_count": len(failed_traces),
        "avg_latency_ms": avg_latency_ms,
        "agent_counts": agent_counts,
        "tool_counts": tool_counts,
        "tool_or_agent_failure_count": len(failure_items),
        "recent_failures": failure_items[:20],
        "report_llm_failed_count": report_llm_failed_count,
        "rag_no_source_count": rag_no_source_count,
        "monitor_attention_count": monitor_attention_count,
        "feedback_count": len(feedback_items),
        "avg_rating": avg_rating,
    }


@router.get("/graph")
def get_agent_graph(current_user: User = Depends(get_current_user)):
    nodes = [
        {"id": agent_name, "label": agent_name, "order": index + 1}
        for index, agent_name in enumerate(AGENT_ORDER)
    ]
    edges = [
        {"source": AGENT_ORDER[index], "target": AGENT_ORDER[index + 1]}
        for index in range(len(AGENT_ORDER) - 1)
    ]
    return {
        "type": "langgraph_state_graph",
        "nodes": nodes,
        "edges": edges,
        "entry": "MemoryAgent",
        "end": "MemoryWriteAgent",
        "note": "实际执行仍由 PlannerAgent 决定哪些业务 Agent 参与；未计划的节点会记录 skipped。",
    }


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
def create_feedback(
    payload: FeedbackCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trace = db.scalar(
        select(AgentTrace).where(
            AgentTrace.id == payload.trace_id,
            AgentTrace.user_id == current_user.id,
        )
    )
    if not trace:
        raise HTTPException(status_code=404, detail="Trace 不存在")
    feedback = AgentFeedback(user_id=current_user.id, **payload.model_dump())
    db.add(feedback)
    db.commit()
    return {"id": feedback.id, "status": "created"}
