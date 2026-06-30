from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..cache import get_json, hashed_cache_key, set_json
from ..dependencies import get_current_user, get_db
from ..models import Document, DocumentChunk, User, WatchlistItem
from ..providers.eastmoney import MarketDataError
from ..rag import answer_with_rag, evaluate_rag_retrieval, ingest_document, search_rag
from ..rag.embeddings import EmbeddingError, embedding_provider
from ..report_crawler import crawl_fund_reports
from ..schemas import (
    DocumentCreate,
    FundReportBatchCrawlRequest,
    FundReportCrawlRequest,
    RAGAnswerRequest,
    RAGEvaluateRequest,
    RAGSearchRequest,
)


router = APIRouter(prefix="/rag", tags=["rag"])


def _safe_rollback(db: Session) -> None:
    try:
        db.rollback()
    except Exception:
        db.invalidate()


@router.get("/documents")
def list_documents(
    fund_code: str | None = Query(default=None, pattern=r"^\d{6}$"),
    doc_type: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    chunk_count = func.count(DocumentChunk.id).label("chunk_count")
    statement = (
        select(Document, chunk_count)
        .outerjoin(DocumentChunk, DocumentChunk.doc_id == Document.id)
        .group_by(Document.id)
        .order_by(Document.publish_date.desc().nullslast(), Document.created_at.desc())
        .limit(limit)
    )
    if fund_code:
        statement = statement.where(Document.fund_code == fund_code)
    if doc_type:
        statement = statement.where(Document.doc_type == doc_type)

    return [
        {
            "id": document.id,
            "fund_code": document.fund_code,
            "title": document.title,
            "doc_type": document.doc_type,
            "publish_date": document.publish_date.isoformat() if document.publish_date else None,
            "source_url": document.source_url,
            "created_at": document.created_at.isoformat() if document.created_at else None,
            "chunk_count": count,
        }
        for document, count in db.execute(statement).all()
    ]


@router.get("/embedding/status")
def embedding_status(_: User = Depends(get_current_user)):
    try:
        vector = embedding_provider.embed("基金风险")
        return {
            "ok": True,
            "provider_model": embedding_provider.name,
            "dimension": len(vector),
        }
    except EmbeddingError as exc:
        return {
            "ok": False,
            "provider_model": embedding_provider.name,
            "error": str(exc),
        }


@router.post("/documents", status_code=status.HTTP_201_CREATED)
def create_document(
    payload: DocumentCreate,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    try:
        return ingest_document(db, payload)
    except EmbeddingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _crawl_single(payload: FundReportCrawlRequest, db: Session) -> dict:
    if payload.source_provider != "eastmoney":
        raise HTTPException(status_code=400, detail="当前仅支持 eastmoney 财报/公告抓取源")
    return crawl_fund_reports(
        db,
        fund_code=payload.fund_code,
        pages=payload.pages,
        per_page=payload.per_page,
        max_documents=payload.max_documents,
        report_only=payload.report_only,
        force_refresh=payload.force_refresh,
    )


@router.post("/crawl/fund-reports")
def crawl_reports(
    payload: FundReportCrawlRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    try:
        return _crawl_single(payload, db)
    except EmbeddingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/crawl/fund-reports/batch")
def crawl_reports_batch(
    payload: FundReportBatchCrawlRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.source_provider != "eastmoney":
        raise HTTPException(status_code=400, detail="当前仅支持 eastmoney 财报/公告抓取源")

    fund_codes = {code for code in payload.fund_codes if code.isdigit() and len(code) == 6}
    if payload.watchlist_group_id:
        rows = db.scalars(
            select(WatchlistItem).where(
                WatchlistItem.group_id == payload.watchlist_group_id,
                WatchlistItem.user_id == current_user.id,
            )
        )
        fund_codes.update(item.fund_code for item in rows)

    if not fund_codes:
        raise HTTPException(status_code=400, detail="请至少提供一个基金代码或有效自选分组")
    if len(fund_codes) > 30:
        raise HTTPException(status_code=400, detail="单次最多批量抓取 30 只基金")

    results = []
    for fund_code in sorted(fund_codes):
        request = FundReportCrawlRequest(
            fund_code=fund_code,
            pages=payload.pages,
            per_page=payload.per_page,
            max_documents=payload.max_documents_per_fund,
            report_only=payload.report_only,
            force_refresh=payload.force_refresh,
            source_provider=payload.source_provider,
        )
        try:
            results.append(_crawl_single(request, db))
        except (EmbeddingError, MarketDataError) as exc:
            _safe_rollback(db)
            results.append(
                {
                    "fund_code": fund_code,
                    "source": payload.source_provider,
                    "error": str(exc),
                    "summary": {"discovered": 0, "ingested": 0, "skipped": 0, "failed": 1},
                }
            )

    return {
        "fund_count": len(results),
        "results": results,
        "summary": {
            "ingested": sum(item.get("summary", {}).get("ingested", 0) for item in results),
            "skipped": sum(item.get("summary", {}).get("skipped", 0) for item in results),
            "failed": sum(item.get("summary", {}).get("failed", 0) for item in results),
        },
    }


@router.post("/search")
def rag_search(
    payload: RAGSearchRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    key = hashed_cache_key(
        "rag",
        {
            "query": payload.query,
            "fund_code": payload.fund_code,
            "doc_types": payload.doc_types,
            "top_k": payload.top_k,
        },
    )
    cached = get_json(key)
    if cached is not None:
        return cached
    try:
        response = search_rag(db, payload)
    except EmbeddingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    set_json(key, response, 3600)
    return response


@router.post("/answer")
def rag_answer(
    payload: RAGAnswerRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    key = hashed_cache_key(
        "rag-answer",
        {
            "query": payload.query,
            "fund_code": payload.fund_code,
            "doc_types": payload.doc_types,
            "top_k": payload.top_k,
            "include_sources": payload.include_sources,
        },
    )
    cached = get_json(key)
    if cached is not None:
        return cached
    try:
        response = answer_with_rag(db, payload)
    except EmbeddingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not payload.include_sources:
        response = {**response, "sources": []}
    set_json(key, response, 1800)
    return response


@router.post("/evaluate")
def rag_evaluate(
    payload: RAGEvaluateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    key = hashed_cache_key(
        "rag-evaluate",
        {
            "query": payload.query,
            "fund_code": payload.fund_code,
            "doc_types": payload.doc_types,
            "top_k": payload.top_k,
            "expected_keywords": payload.expected_keywords,
        },
    )
    cached = get_json(key)
    if cached is not None:
        return cached
    try:
        response = evaluate_rag_retrieval(db, payload)
    except EmbeddingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    set_json(key, response, 1800)
    return response
