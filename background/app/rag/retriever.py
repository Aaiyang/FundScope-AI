from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache

from sqlalchemy import bindparam, select, text
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Document, DocumentChunk, Fund
from .embeddings import (
    cosine_dense,
    cosine_sparse,
    dumps_embedding,
    embedding_provider,
    loads_embedding,
    pgvector_literal,
    token_counts,
)


@dataclass
class RetrievedChunk:
    document_id: str
    chunk_id: str
    chunk_index: int
    title: str
    doc_type: str
    fund_code: str | None
    publish_date: str | None
    source_url: str
    content: str
    score: float
    vector_score: float
    keyword_score: float
    metadata: dict
    embedding_vector: list[float] = field(default_factory=list, repr=False)

    def to_dict(self) -> dict:
        return {
            "document_id": self.document_id,
            "chunk_id": self.chunk_id,
            "chunk_index": self.chunk_index,
            "title": self.title,
            "doc_type": self.doc_type,
            "fund_code": self.fund_code,
            "publish_date": self.publish_date,
            "source_url": self.source_url,
            "content": self.content,
            "snippet": self.content[:220],
            "score": round(self.score, 4),
            "vector_score": round(self.vector_score, 4),
            "keyword_score": round(self.keyword_score, 4),
            "metadata": self.metadata,
        }


DOMAIN_EXPANSIONS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("季报", "季度", "一季报", "二季报", "三季报", "四季报"), ("季度报告", "定期报告", "投资策略", "后市展望")),
    (("年报", "年度", "半年报", "中报"), ("年度报告", "半年度报告", "管理人报告", "投资回顾")),
    (("风险", "回撤", "波动"), ("风险因素", "不确定性", "最大回撤", "净值波动", "行业集中度")),
    (("持仓", "重仓", "调仓"), ("前十大重仓股", "行业配置", "资产配置", "股票仓位")),
    (("经理", "基金经理", "后市"), ("基金经理观点", "投资策略", "市场展望", "管理人")),
    (("规模", "申购", "赎回"), ("基金规模", "份额变化", "流动性", "大额赎回")),
    (("白酒", "消费"), ("消费场景", "白酒板块", "食品饮料", "估值修复")),
    (("新能源", "光伏", "锂电"), ("新能源板块", "产业链", "需求变化", "价格波动")),
    (("半导体", "芯片", "CPO", "算力"), ("科技成长", "电子行业", "通信设备", "AI算力")),
)


def expand_rag_query(db: Session, query: str, fund_code: str | None = None) -> dict:
    """Lightweight financial-domain query expansion.

    It is deterministic and does not call an LLM, so retrieval remains usable
    even when the chat model is not configured. The original query is still
    kept as the main signal; expansion only helps recall common report wording.
    """

    additions: list[str] = []
    normalized = query.lower()
    if fund_code:
        fund = db.get(Fund, fund_code)
        if fund and fund.fund_name:
            additions.extend([fund_code, fund.fund_name])
    for triggers, terms in DOMAIN_EXPANSIONS:
        if any(trigger.lower() in normalized for trigger in triggers):
            additions.extend(terms)
    deduped = list(dict.fromkeys(item for item in additions if item and item not in query))
    expanded_query = " ".join([query, *deduped]).strip()
    return {
        "enabled": bool(deduped),
        "original_query": query,
        "expanded_query": expanded_query,
        "added_terms": deduped,
    }


def ensure_chunk_embedding(db: Session, chunk: DocumentChunk) -> list[float]:
    vector = loads_embedding(chunk.embedding)
    if vector and chunk.embedding_model == embedding_provider.name:
        return vector
    vector = embedding_provider.embed(chunk.content)
    chunk.embedding = dumps_embedding(vector)
    chunk.embedding_model = embedding_provider.name
    if not chunk.token_count:
        chunk.token_count = len(token_counts(chunk.content))
    db.flush()
    maybe_update_pgvector(db, chunk.id, vector)
    return vector


@lru_cache(maxsize=1)
def _pgvector_column_available(database_url: str) -> bool:
    from ..database import engine

    if engine.dialect.name != "postgresql":
        return False
    try:
        with engine.connect() as connection:
            return bool(
                connection.scalar(
                    text(
                        """
                        SELECT 1
                        FROM information_schema.columns
                        WHERE table_name = 'document_chunks'
                          AND column_name = 'embedding_vector'
                        LIMIT 1
                        """
                    )
                )
            )
    except Exception:
        return False


def maybe_update_pgvector(db: Session, chunk_id: str, vector: list[float]) -> None:
    bind = db.get_bind()
    if bind.dialect.name != "postgresql":
        return
    if len(vector) != settings.embedding_dimension:
        return
    if not _pgvector_column_available(str(bind.url)):
        return
    db.execute(
        text("UPDATE document_chunks SET embedding_vector = CAST(:embedding AS vector) WHERE id = :chunk_id"),
        {"embedding": pgvector_literal(vector), "chunk_id": chunk_id},
    )


def _pgvector_candidate_ids(
    db: Session,
    *,
    query_vector: list[float],
    fund_code: str | None,
    doc_types: list[str] | None,
    candidate_limit: int,
) -> tuple[list[tuple[str, float]], dict]:
    bind = db.get_bind()
    diagnostics = {
        "available": False,
        "reason": "",
        "candidate_count": 0,
    }
    if bind.dialect.name != "postgresql":
        diagnostics["reason"] = "not_postgresql"
        return [], diagnostics
    if len(query_vector) != settings.embedding_dimension:
        diagnostics["reason"] = "dimension_mismatch"
        diagnostics["query_dimension"] = len(query_vector)
        diagnostics["configured_dimension"] = settings.embedding_dimension
        return [], diagnostics
    if not _pgvector_column_available(str(bind.url)):
        diagnostics["reason"] = "embedding_vector_column_missing"
        return [], diagnostics

    filters = ["chunk.embedding_vector IS NOT NULL"]
    params: dict[str, object] = {
        "query_vector": pgvector_literal(query_vector),
        "limit": candidate_limit,
    }
    bindparams = []
    if fund_code:
        filters.append("document.fund_code = :fund_code")
        params["fund_code"] = fund_code
    if doc_types:
        filters.append("document.doc_type IN :doc_types")
        params["doc_types"] = list(doc_types)
        bindparams.append(bindparam("doc_types", expanding=True))

    sql = text(
        f"""
        SELECT
            chunk.id AS chunk_id,
            1 - (chunk.embedding_vector <=> CAST(:query_vector AS vector)) AS vector_score
        FROM document_chunks chunk
        JOIN documents document ON document.id = chunk.doc_id
        WHERE {" AND ".join(filters)}
        ORDER BY chunk.embedding_vector <=> CAST(:query_vector AS vector)
        LIMIT :limit
        """
    )
    if bindparams:
        sql = sql.bindparams(*bindparams)
    try:
        rows = db.execute(sql, params).all()
    except Exception as exc:
        diagnostics["reason"] = f"pgvector_query_failed: {exc}"
        return [], diagnostics
    candidates = [(str(row.chunk_id), float(row.vector_score or 0)) for row in rows]
    diagnostics.update(
        {
            "available": True,
            "reason": "ok",
            "candidate_count": len(candidates),
        }
    )
    return candidates, diagnostics


def _recent_candidate_rows(
    db: Session,
    *,
    fund_code: str | None,
    doc_types: list[str] | None,
    candidate_limit: int,
):
    statement = select(DocumentChunk, Document).join(Document, Document.id == DocumentChunk.doc_id)
    if fund_code:
        statement = statement.where(Document.fund_code == fund_code)
    if doc_types:
        statement = statement.where(Document.doc_type.in_(doc_types))
    statement = statement.order_by(Document.publish_date.desc().nullslast(), Document.created_at.desc()).limit(candidate_limit)
    return list(db.execute(statement).all())


def _rows_for_chunk_ids(db: Session, chunk_ids: list[str]):
    if not chunk_ids:
        return []
    rows = list(
        db.execute(
            select(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.doc_id)
            .where(DocumentChunk.id.in_(chunk_ids))
        ).all()
    )
    row_by_id = {chunk.id: (chunk, document) for chunk, document in rows}
    return [row_by_id[chunk_id] for chunk_id in chunk_ids if chunk_id in row_by_id]


def _mmr_rerank(results: list[RetrievedChunk], *, top_k: int, lambda_mult: float = 0.72) -> list[RetrievedChunk]:
    if len(results) <= top_k:
        return results[:top_k]
    selected: list[RetrievedChunk] = []
    candidates = results[:]
    while candidates and len(selected) < top_k:
        best_index = 0
        best_score = float("-inf")
        for index, candidate in enumerate(candidates):
            max_similarity = max(
                (cosine_dense(candidate.embedding_vector, item.embedding_vector) for item in selected),
                default=0.0,
            )
            same_document_penalty = 0.05 if any(item.document_id == candidate.document_id for item in selected) else 0.0
            mmr_score = lambda_mult * candidate.score - (1 - lambda_mult) * max_similarity - same_document_penalty
            if mmr_score > best_score:
                best_index = index
                best_score = mmr_score
        selected.append(candidates.pop(best_index))
    return selected


def _quality_metrics(results: list[RetrievedChunk], requested_top_k: int) -> dict:
    if not results:
        return {
            "best_score": 0,
            "average_score": 0,
            "source_diversity": 0,
            "returned_count": 0,
            "coverage": "empty",
        }
    best_score = max(item.score for item in results)
    average_score = sum(item.score for item in results) / len(results)
    source_diversity = len({item.document_id for item in results}) / len(results)
    if best_score >= 0.45 and len(results) >= min(2, requested_top_k):
        coverage = "strong"
    elif best_score >= 0.18:
        coverage = "usable"
    else:
        coverage = "weak"
    return {
        "best_score": round(best_score, 4),
        "average_score": round(average_score, 4),
        "source_diversity": round(source_diversity, 4),
        "returned_count": len(results),
        "coverage": coverage,
    }


def hybrid_search(
    db: Session,
    *,
    query: str,
    fund_code: str | None = None,
    doc_types: list[str] | None = None,
    top_k: int = 5,
    candidate_limit: int = 200,
    enable_query_expansion: bool = True,
    enable_mmr: bool = True,
    return_diagnostics: bool = False,
) -> list[RetrievedChunk] | tuple[list[RetrievedChunk], dict]:
    query_profile = expand_rag_query(db, query, fund_code) if enable_query_expansion else {
        "enabled": False,
        "original_query": query,
        "expanded_query": query,
        "added_terms": [],
    }
    expanded_query = query_profile["expanded_query"]
    query_vector = embedding_provider.embed(expanded_query)
    query_terms = token_counts(expanded_query)
    results: list[RetrievedChunk] = []

    pgvector_candidates, pgvector_diagnostics = _pgvector_candidate_ids(
        db,
        query_vector=query_vector,
        fund_code=fund_code,
        doc_types=doc_types,
        candidate_limit=candidate_limit,
    )
    candidate_rows = _rows_for_chunk_ids(db, [item[0] for item in pgvector_candidates])
    candidate_source = "pgvector" if candidate_rows else "recent_scan"
    if len(candidate_rows) < min(candidate_limit, max(top_k * 4, 20)):
        existing_ids = {chunk.id for chunk, _document in candidate_rows}
        for chunk, document in _recent_candidate_rows(
            db,
            fund_code=fund_code,
            doc_types=doc_types,
            candidate_limit=candidate_limit,
        ):
            if chunk.id not in existing_ids:
                candidate_rows.append((chunk, document))
                existing_ids.add(chunk.id)
            if len(candidate_rows) >= candidate_limit:
                break
    if candidate_source == "pgvector" and len(candidate_rows) > len(pgvector_candidates):
        candidate_source = "pgvector+recent_scan"

    for chunk, document in candidate_rows:
        chunk_vector = ensure_chunk_embedding(db, chunk)
        vector_score = max(0.0, cosine_dense(query_vector, chunk_vector))
        keyword_score = max(0.0, cosine_sparse(query_terms, token_counts(chunk.content)))
        recency_bonus = 0.03 if document.publish_date else 0.0
        score = vector_score * 0.68 + keyword_score * 0.29 + recency_bonus
        if score <= 0:
            continue
        try:
            metadata = json.loads(chunk.metadata_json or "{}")
        except ValueError:
            metadata = {}
        results.append(
            RetrievedChunk(
                document_id=document.id,
                chunk_id=chunk.id,
                chunk_index=chunk.chunk_index,
                title=document.title,
                doc_type=document.doc_type,
                fund_code=document.fund_code,
                publish_date=document.publish_date.isoformat() if document.publish_date else None,
                source_url=document.source_url,
                content=chunk.content,
                score=score,
                vector_score=vector_score,
                keyword_score=keyword_score,
                metadata={
                    **metadata,
                    "embedding_model": chunk.embedding_model or settings.embedding_model,
                },
                embedding_vector=chunk_vector,
            )
        )
    db.flush()
    ranked = sorted(results, key=lambda item: item.score, reverse=True)
    returned = _mmr_rerank(ranked, top_k=top_k) if enable_mmr else ranked[:top_k]
    diagnostics = {
        "mode": "pgvector_hybrid_mmr" if candidate_source.startswith("pgvector") and enable_mmr else (
            "hybrid_mmr" if enable_mmr else "hybrid"
        ),
        "candidate_source": candidate_source,
        "candidate_count": len(candidate_rows),
        "scored_count": len(ranked),
        "returned_count": len(returned),
        "pgvector": pgvector_diagnostics,
        "query_expansion": query_profile,
        "rerank": {
            "enabled": enable_mmr,
            "method": "mmr" if enable_mmr else "score_sort",
            "lambda": 0.72 if enable_mmr else None,
        },
        "quality": _quality_metrics(returned, top_k),
        "embedding_model": embedding_provider.name,
        "embedding_dimension": embedding_provider.dimension,
    }
    if return_diagnostics:
        return returned, diagnostics
    return returned
