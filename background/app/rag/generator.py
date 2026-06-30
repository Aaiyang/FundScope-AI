from __future__ import annotations

from ..llm import ChatPromptTemplate, LLMError, llm_client
from ..services import DISCLAIMER
from .retriever import RetrievedChunk


def confidence_from_sources(sources: list[RetrievedChunk]) -> str:
    if not sources:
        return "low"
    best = sources[0].score
    if best >= 0.45 and len(sources) >= 2:
        return "high"
    if best >= 0.18:
        return "medium"
    return "low"


def generate_no_source_answer(query: str) -> dict:
    return {
        "answer": (
            f"针对“{query}”，当前资料库没有检索到足够相关的内容，系统未调用大模型生成分析。\n"
            "请先补充基金公告、季报、年报或研究材料后再提问。"
        ),
        "confidence": "low",
        "insufficient": True,
        "generator": "retrieval_empty",
    }


def generate_llm_failure_answer(
    *,
    query: str,
    sources: list[RetrievedChunk],
    reason: str,
    generator: str,
) -> dict:
    reason = reason.strip() or "未知错误"
    source_count = len(sources)
    return {
        "answer": (
            f"针对“{query}”，资料检索已完成，命中 {source_count} 条来源，"
            "但大模型调用失败，系统未生成基金分析回答。\n\n"
            f"失败原因：{reason}\n\n"
            "请检查大模型服务地址、模型名称、API Key、网络连接或服务额度后重试。"
        ),
        "confidence": confidence_from_sources(sources),
        "insufficient": True,
        "generator": generator,
        "generator_error": reason,
    }


def _source_block(sources: list[RetrievedChunk]) -> str:
    blocks = []
    for index, source in enumerate(sources, 1):
        content = source.content.strip()
        if len(content) > 1200:
            content = content[:1200] + "……"
        blocks.append(
            "\n".join(
                [
                    f"[{index}] 标题：{source.title}",
                    f"类型：{source.doc_type}",
                    f"基金代码：{source.fund_code or '-'}",
                    f"发布日期：{source.publish_date or '-'}",
                    f"检索分数：{source.score:.4f}",
                    f"内容：{content}",
                ]
            )
        )
    return "\n\n".join(blocks)


def generate_llm_answer(query: str, sources: list[RetrievedChunk]) -> dict:
    confidence = confidence_from_sources(sources)
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "你是基金研究 RAG 助手。你必须只依据给定资料回答，不能编造来源。"
                "如果资料不足，要明确说资料不足。回答要使用中文，结构清晰，适合普通投资者阅读。"
                "不要给出确定性收益承诺，不要直接下买卖指令。每个关键结论尽量标注来源编号，如 [1]。"
            ),
            (
                "user",
                "用户问题：{query}\n\n"
                "检索资料：\n{source_block}\n\n"
                "请输出：\n"
                "1. 直接回答\n"
                "2. 依据与证据\n"
                "3. 需要继续补充/复核的信息\n"
            ),
        ]
    )
    answer = llm_client.invoke_prompt(
        prompt,
        {
            "query": query,
            "source_block": _source_block(sources),
        },
        temperature=0.15,
        max_tokens=min(1800, llm_client.max_tokens),
    )
    if DISCLAIMER not in answer:
        answer = f"{answer}\n\n{DISCLAIMER}"
    return {
        "answer": answer,
        "confidence": confidence,
        "insufficient": confidence == "low",
        "generator": llm_client.generator_name,
    }


def generate_answer(query: str, sources: list[RetrievedChunk]) -> dict:
    if not sources:
        return generate_no_source_answer(query)
    if not llm_client.enabled:
        return generate_llm_failure_answer(
            query=query,
            sources=sources,
            reason=llm_client.disabled_reason,
            generator="llm_unavailable",
        )
    try:
        return generate_llm_answer(query, sources)
    except LLMError as exc:
        return generate_llm_failure_answer(
            query=query,
            sources=sources,
            reason=str(exc),
            generator="llm_error",
        )
