from __future__ import annotations

import json
import re

from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..cache import cache_key, delete_pattern
from ..models import Document, DocumentChunk, Fund
from ..schemas import DocumentCreate, RAGAnswerRequest, RAGEvaluateRequest, RAGSearchRequest
from ..services import ensure_fund
from .chunker import chunk_text
from .embeddings import dumps_embedding, embedding_provider
from .generator import generate_answer
from .retriever import hybrid_search, maybe_update_pgvector


def ingest_document(
    db: Session,
    payload: DocumentCreate,
    *,
    auto_create_fund: bool = False,
    replace_document_id: str | None = None,
) -> dict:
    chunks = chunk_text(payload.content)
    embedded_chunks = []
    for chunk in chunks:
        vector = embedding_provider.embed(chunk.content)
        embedded_chunks.append((chunk, vector))

    if payload.fund_code:
        if auto_create_fund and db.get(Fund, payload.fund_code) is None:
            db.add(
                Fund(
                    fund_code=payload.fund_code,
                    fund_name=payload.fund_code,
                    fund_type="待同步",
                    risk_level="待评估",
                    data_source="rag_auto_create",
                )
            )
            db.flush()
        else:
            ensure_fund(db, payload.fund_code)
    if replace_document_id:
        existing = db.get(Document, replace_document_id)
        if existing:
            db.execute(delete(DocumentChunk).where(DocumentChunk.doc_id == existing.id))
            db.delete(existing)
            db.flush()
    document = Document(**payload.model_dump(exclude={"content"}))
    db.add(document)
    db.flush()

    for chunk, vector in embedded_chunks:
        row = DocumentChunk(
            doc_id=document.id,
            chunk_index=chunk.index,
            content=chunk.content,
            token_count=chunk.token_count,
            metadata_json=json.dumps(chunk.metadata, ensure_ascii=False),
            embedding=dumps_embedding(vector),
            embedding_model=embedding_provider.name,
        )
        db.add(row)
        db.flush()
        maybe_update_pgvector(db, row.id, vector)

    db.commit()
    delete_pattern(cache_key("rag", "*"))
    if payload.fund_code:
        delete_pattern(cache_key("fund", "report", payload.fund_code))
    return {
        "id": document.id,
        "chunks": len(chunks),
        "embedding_model": embedding_provider.name,
        "embedding_dimension": embedding_provider.dimension,
    }


def search_rag(db: Session, payload: RAGSearchRequest) -> dict:
    sources, diagnostics = hybrid_search(
        db,
        query=payload.query,
        fund_code=payload.fund_code,
        doc_types=payload.doc_types,
        top_k=payload.top_k,
        return_diagnostics=True,
    )
    db.commit()
    return {
        "query": payload.query,
        "results": [source.to_dict() for source in sources],
        "insufficient": not bool(sources),
        "quality_metrics": diagnostics["quality"],
        "retrieval": {
            "mode": "hybrid",
            "advanced_mode": diagnostics["mode"],
            "candidate_source": diagnostics["candidate_source"],
            "embedding_model": embedding_provider.name,
            "embedding_dimension": embedding_provider.dimension,
            "query_expansion": diagnostics["query_expansion"],
            "rerank": diagnostics["rerank"],
            "pgvector": diagnostics["pgvector"],
            "candidate_count": diagnostics["candidate_count"],
            "scored_count": diagnostics["scored_count"],
        },
    }


def citation_metrics(answer: str, source_count: int) -> dict:
    cited = sorted(
        {
            int(value)
            for value in re.findall(r"\[(\d{1,2})\]", answer or "")
            if 1 <= int(value) <= source_count
        }
    )
    expected = min(source_count, 3) if source_count else 0
    coverage = round(len(cited) / expected, 4) if expected else None
    return {
        "source_count": source_count,
        "valid_citations": cited,
        "valid_citation_count": len(cited),
        "expected_min_citations": expected,
        "citation_coverage": coverage,
        "missing_citations": bool(source_count and not cited),
    }


def answer_with_rag(db: Session, payload: RAGAnswerRequest | str, **kwargs) -> dict:
    if isinstance(payload, str):
        request = RAGAnswerRequest(query=payload, **kwargs)
    else:
        request = payload
    sources, diagnostics = hybrid_search(
        db,
        query=request.query,
        fund_code=request.fund_code,
        doc_types=request.doc_types,
        top_k=request.top_k,
        return_diagnostics=True,
    )
    db.commit()
    generated = generate_answer(request.query, sources)
    citations = citation_metrics(generated["answer"], len(sources))
    return {
        "query": request.query,
        "answer": generated["answer"],
        "sources": [source.to_dict() for source in sources],
        "confidence": generated["confidence"],
        "insufficient": generated["insufficient"],
        "generator": generated.get("generator", "unknown"),
        "generator_error": generated.get("generator_error", ""),
        "citation_metrics": citations,
        "quality_metrics": diagnostics["quality"],
        "retrieval": {
            "mode": "hybrid",
            "advanced_mode": diagnostics["mode"],
            "candidate_source": diagnostics["candidate_source"],
            "embedding_model": embedding_provider.name,
            "embedding_dimension": embedding_provider.dimension,
            "query_expansion": diagnostics["query_expansion"],
            "rerank": diagnostics["rerank"],
            "pgvector": diagnostics["pgvector"],
            "candidate_count": diagnostics["candidate_count"],
            "scored_count": diagnostics["scored_count"],
        },
    }


def evaluate_rag_retrieval(db: Session, payload: RAGEvaluateRequest) -> dict:
    sources, diagnostics = hybrid_search(
        db,
        query=payload.query,
        fund_code=payload.fund_code,
        doc_types=payload.doc_types,
        top_k=payload.top_k,
        return_diagnostics=True,
    )
    db.commit()
    joined_content = "\n".join(source.content for source in sources).lower()
    expected_keywords = [keyword.strip() for keyword in payload.expected_keywords if keyword.strip()]
    matched_keywords = [
        keyword
        for keyword in expected_keywords
        if keyword.lower() in joined_content
    ]
    keyword_coverage = (
        round(len(matched_keywords) / len(expected_keywords), 4)
        if expected_keywords
        else None
    )
    source_urls = {source.source_url for source in sources if source.source_url}
    quality = diagnostics["quality"]
    attention = []
    if not sources:
        attention.append("当前查询没有召回来源，需要补充文档或调整问题关键词。")
    elif quality["coverage"] == "weak":
        attention.append("最高相关度偏低，建议检查文档是否覆盖该问题。")
    if keyword_coverage is not None and keyword_coverage < 0.5:
        attention.append("期望关键词覆盖不足，可能需要改进切分、查询扩展或补充材料。")
    if len(source_urls) <= 1 and len(sources) >= 3:
        attention.append("召回结果来源过于集中，建议增加多份报告或公告以提高可复核性。")
    return {
        "query": payload.query,
        "results": [source.to_dict() for source in sources],
        "quality_metrics": {
            **quality,
            "expected_keyword_count": len(expected_keywords),
            "matched_keyword_count": len(matched_keywords),
            "keyword_coverage": keyword_coverage,
            "matched_keywords": matched_keywords,
            "source_url_count": len(source_urls),
        },
        "retrieval": {
            "mode": "hybrid",
            "advanced_mode": diagnostics["mode"],
            "candidate_source": diagnostics["candidate_source"],
            "query_expansion": diagnostics["query_expansion"],
            "rerank": diagnostics["rerank"],
            "pgvector": diagnostics["pgvector"],
            "candidate_count": diagnostics["candidate_count"],
            "scored_count": diagnostics["scored_count"],
            "embedding_model": embedding_provider.name,
            "embedding_dimension": embedding_provider.dimension,
        },
        "attention": attention,
    }
