from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AgentTrace, UserMemory
from ..rag.embeddings import (
    EmbeddingError,
    cosine_dense,
    cosine_sparse,
    dumps_embedding,
    embedding_provider,
    loads_embedding,
    token_counts,
)


SHORT_TERM_TURN_LIMIT = 6
LONG_TERM_MEMORY_LIMIT = 8


def extract_fund_codes(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"(?<!\d)(\d{6})(?!\d)", text or "")))


def load_short_term_memory(
    db: Session,
    *,
    user_id: str,
    session_id: str,
    current_trace_id: str | None = None,
    limit: int = SHORT_TERM_TURN_LIMIT,
) -> list[dict[str, Any]]:
    statement = (
        select(AgentTrace)
        .where(
            AgentTrace.user_id == user_id,
            AgentTrace.session_id == session_id,
            AgentTrace.status == "completed",
            AgentTrace.final_answer != "",
        )
        .order_by(AgentTrace.created_at.desc())
        .limit(limit)
    )
    if current_trace_id:
        statement = statement.where(AgentTrace.id != current_trace_id)
    rows = list(db.scalars(statement))
    turns = []
    for row in reversed(rows):
        fund_codes = extract_fund_codes(f"{row.user_query}\n{row.final_answer}")
        turns.append(
            {
                "trace_id": row.id,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "intent": row.intent,
                "user": row.user_query,
                "assistant": row.final_answer[:1600],
                "fund_codes": fund_codes,
            }
        )
    return turns


def turns_to_langchain_messages(turns: list[dict[str, Any]]) -> list[Any]:
    messages = []
    for turn in turns:
        messages.append(HumanMessage(content=turn.get("user", "")))
        messages.append(AIMessage(content=turn.get("assistant", "")))
    return messages


def load_long_term_memory(
    db: Session,
    *,
    user_id: str,
    query: str,
    limit: int = LONG_TERM_MEMORY_LIMIT,
) -> tuple[list[dict[str, Any]], list[str]]:
    rows = list(
        db.scalars(
            select(UserMemory)
            .where(UserMemory.user_id == user_id)
            .order_by(UserMemory.updated_at.desc())
            .limit(200)
        )
    )
    if not rows:
        return [], []

    errors: list[str] = []
    query_embedding: list[float] = []
    try:
        query_embedding = embedding_provider.embed(query)
    except EmbeddingError as exc:
        errors.append(f"长期记忆向量检索不可用：{exc}")

    query_terms = token_counts(query)
    scored = []
    for row in rows:
        lexical_score = cosine_sparse(query_terms, token_counts(row.content))
        vector_score = 0.0
        if query_embedding and row.embedding:
            vector_score = cosine_dense(query_embedding, loads_embedding(row.embedding))
        recency_boost = min(max(row.importance, 0.0), 1.0) * 0.05
        score = vector_score * 0.7 + lexical_score * 0.25 + recency_boost
        if score > 0 or row.memory_type in {"risk_preference", "investment_preference"}:
            scored.append((score, row))

    scored.sort(key=lambda item: item[0], reverse=True)
    memories = []
    for score, row in scored[:limit]:
        memories.append(
            {
                "id": row.id,
                "memory_type": row.memory_type,
                "content": row.content,
                "source": row.source,
                "importance": row.importance,
                "score": round(score, 6),
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
        )
    return memories, errors


def build_memory_context(
    db: Session,
    *,
    user_id: str,
    session_id: str,
    message: str,
    current_trace_id: str | None = None,
) -> dict[str, Any]:
    short_term = load_short_term_memory(
        db,
        user_id=user_id,
        session_id=session_id,
        current_trace_id=current_trace_id,
    )
    long_term, errors = load_long_term_memory(db, user_id=user_id, query=message)
    recent_fund_codes: list[str] = []
    for turn in reversed(short_term):
        for code in turn.get("fund_codes", []):
            if code not in recent_fund_codes:
                recent_fund_codes.append(code)
    prompt = format_memory_prompt(short_term, long_term, errors)
    return {
        "status": "partial" if errors else "success",
        "short_term": short_term,
        "long_term": long_term,
        "recent_fund_codes": recent_fund_codes[:5],
        "errors": errors,
        "prompt": prompt,
        "langchain_message_count": len(turns_to_langchain_messages(short_term)),
    }


def format_memory_prompt(
    short_term: list[dict[str, Any]],
    long_term: list[dict[str, Any]],
    errors: list[str] | None = None,
) -> str:
    sections = []
    if short_term:
        lines = ["短期会话记忆："]
        for index, turn in enumerate(short_term, 1):
            lines.append(f"{index}. 用户：{turn.get('user')}")
            lines.append(f"   助手：{turn.get('assistant')}")
        sections.append("\n".join(lines))
    if long_term:
        lines = ["长期用户记忆："]
        for index, item in enumerate(long_term, 1):
            lines.append(f"{index}. [{item.get('memory_type')}] {item.get('content')}")
        sections.append("\n".join(lines))
    if errors:
        sections.append("记忆检索错误：\n" + "\n".join(f"- {item}" for item in errors))
    return "\n\n".join(sections)


def extract_memory_candidates(state: dict[str, Any]) -> list[dict[str, Any]]:
    message = state.get("message", "")
    intent_result = state.get("intent_result", {}) or {}
    candidates: list[dict[str, Any]] = []

    risk_keywords = [
        ("保守", "用户偏好偏保守，倾向低波动和风险控制。"),
        ("低风险", "用户偏好低风险，回答应突出回撤、波动和风险控制。"),
        ("稳健", "用户偏好稳健型基金分析，回答应平衡收益和风险。"),
        ("均衡", "用户偏好均衡型配置。"),
        ("激进", "用户可接受较高波动，但仍需要明确风险提示。"),
        ("高风险", "用户关注高风险/高波动资产，需要强调回撤和仓位风险。"),
    ]
    for keyword, content in risk_keywords:
        if keyword in message:
            candidates.append(
                {
                    "memory_type": "risk_preference",
                    "content": content,
                    "importance": 0.9,
                    "metadata": {"keyword": keyword},
                }
            )
            break

    horizon_keywords = [
        ("短线", "用户关注短期表现和短期波动。"),
        ("长期", "用户关注长期持有视角。"),
        ("定投", "用户关注定投场景。"),
        ("一年", "用户关注一年左右的投资周期。"),
        ("三年", "用户关注三年左右的投资周期。"),
    ]
    horizon_anchors = ["持有", "投资", "周期", "计划", "打算", "偏好", "定投", "短线", "长期"]
    for keyword, content in horizon_keywords:
        if keyword in message and any(anchor in message for anchor in horizon_anchors):
            candidates.append(
                {
                    "memory_type": "investment_preference",
                    "content": content,
                    "importance": 0.7,
                    "metadata": {"keyword": keyword},
                }
            )
            break

    fund_codes = intent_result.get("fund_codes") or extract_fund_codes(message)
    for code in fund_codes:
        candidates.append(
            {
                "memory_type": "watch_fund",
                "content": f"用户近期关注基金代码 {code}。",
                "importance": 0.6,
                "metadata": {"fund_code": code},
            }
        )

    for topic in intent_result.get("sector_keywords") or []:
        candidates.append(
            {
                "memory_type": "watch_topic",
                "content": f"用户关注主题/赛道：{topic}。",
                "importance": 0.55,
                "metadata": {"topic": topic},
            }
        )

    return _dedupe_candidates(candidates)


def save_long_term_memories(db: Session, *, user_id: str, state: dict[str, Any]) -> dict[str, Any]:
    candidates = extract_memory_candidates(state)
    saved = []
    errors = []
    for candidate in candidates:
        row = db.scalar(
            select(UserMemory)
            .where(
                UserMemory.user_id == user_id,
                UserMemory.memory_type == candidate["memory_type"],
                UserMemory.content == candidate["content"],
            )
            .limit(1)
        )
        if row is None:
            row = UserMemory(
                user_id=user_id,
                memory_type=candidate["memory_type"],
                content=candidate["content"],
                source="agent",
                importance=candidate["importance"],
                metadata_json=json.dumps(candidate.get("metadata") or {}, ensure_ascii=False),
            )
            db.add(row)
        else:
            row.importance = max(row.importance, candidate["importance"])
            row.metadata_json = json.dumps(candidate.get("metadata") or {}, ensure_ascii=False)

        if not row.embedding:
            try:
                vector = embedding_provider.embed(row.content)
                row.embedding = dumps_embedding(vector)
                row.embedding_model = embedding_provider.name
            except EmbeddingError as exc:
                errors.append(f"长期记忆已保存文本，但向量化失败：{exc}")
                metadata = candidate.get("metadata") or {}
                metadata["embedding_error"] = str(exc)
                row.metadata_json = json.dumps(metadata, ensure_ascii=False)
        saved.append({"memory_type": row.memory_type, "content": row.content})

    db.commit()
    return {
        "status": "partial" if errors else "success",
        "saved_count": len(saved),
        "saved": saved,
        "errors": errors,
    }


def _dedupe_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = set()
    result = []
    for item in candidates:
        key = (item.get("memory_type"), item.get("content"))
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result
