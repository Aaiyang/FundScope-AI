from __future__ import annotations

from dataclasses import asdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from .cache import cache_key, delete_pattern
from .models import Document
from .providers.eastmoney import EastMoneyProvider, FundAnnouncementItem, eastmoney_provider
from .rag.embeddings import EmbeddingError
from .rag.pipeline import ingest_document
from .schemas import DocumentCreate


PERIODIC_REPORT_KEYWORDS = (
    "定期报告",
    "季度报告",
    "第1季度报告",
    "第2季度报告",
    "第3季度报告",
    "第4季度报告",
    "年度报告",
    "中期报告",
    "半年度报告",
    "年报",
    "季报",
    # Compatibility with data that may have been mojibake-decoded earlier.
    "瀹氭湡鎶ュ憡",
    "瀛ｅ害鎶ュ憡",
    "骞村害鎶ュ憡",
)


def is_periodic_report(item: FundAnnouncementItem) -> bool:
    if item.category in {"定期报告", "瀹氭湡鎶ュ憡"}:
        return True
    return any(keyword in item.title for keyword in PERIODIC_REPORT_KEYWORDS)


def _document_type(item: FundAnnouncementItem) -> str:
    return "fund_periodic_report" if is_periodic_report(item) else "fund_announcement"


def _source_url(item: FundAnnouncementItem) -> str:
    return item.detail_url or item.pdf_url or f"eastmoney://fund-announcement/{item.announcement_id}"


def _document_exists(db: Session, fund_code: str, source_url: str) -> Document | None:
    return db.scalar(
        select(Document).where(
            Document.fund_code == fund_code,
            Document.source_url == source_url,
        )
    )


def _safe_rollback(db: Session) -> None:
    try:
        db.rollback()
    except Exception:
        # The original failure may already have closed the DB connection.
        # Invalidate lets SQLAlchemy reconnect on the next operation instead
        # of raising another exception that masks the useful error.
        db.invalidate()


def _content_for_rag(item: FundAnnouncementItem, content: str, pdf_url: str) -> str:
    lines = [
        f"标题：{item.title}",
        f"基金代码：{item.fund_code}",
        f"公告类型：{item.category}",
        f"公告日期：{item.publish_date.isoformat() if item.publish_date else ''}",
        f"公告编号：{item.announcement_id}",
        f"PDF原文：{pdf_url or item.pdf_url}",
        "",
        "正文：",
        content,
    ]
    return "\n".join(lines).strip()


def crawl_fund_reports(
    db: Session,
    *,
    fund_code: str,
    pages: int = 2,
    per_page: int = 20,
    max_documents: int = 5,
    report_only: bool = True,
    force_refresh: bool = False,
    provider: EastMoneyProvider | None = None,
) -> dict:
    provider = provider or eastmoney_provider
    discovered: list[FundAnnouncementItem] = []
    total_records = 0

    for page in range(1, pages + 1):
        items, records = provider.fetch_fund_announcements(
            fund_code,
            page=page,
            per_page=per_page,
            announcement_type=3 if report_only else 0,
        )
        total_records = max(total_records, records)
        for item in items:
            if report_only and not is_periodic_report(item):
                continue
            discovered.append(item)
            if len(discovered) >= max_documents:
                break
        if len(discovered) >= max_documents:
            break

    ingested = []
    skipped = []
    failed = []

    for item in discovered[:max_documents]:
        source_url = _source_url(item)
        existing = _document_exists(db, item.fund_code, source_url)
        existing_id = existing.id if existing else None
        if existing and not force_refresh:
            skipped.append(
                {
                    "title": item.title,
                    "announcement_id": item.announcement_id,
                    "reason": "already_exists",
                    "document_id": existing.id,
                }
            )
            db.rollback()
            continue
        db.rollback()

        try:
            content = provider.fetch_fund_announcement_content(item)
            document_payload = DocumentCreate(
                fund_code=item.fund_code,
                title=content.title or item.title,
                doc_type=_document_type(item),
                publish_date=content.publish_date or item.publish_date,
                source_url=source_url,
                content=_content_for_rag(item, content.content, content.pdf_url),
            )
            result = ingest_document(
                db,
                document_payload,
                auto_create_fund=True,
                replace_document_id=existing_id if force_refresh else None,
            )
            ingested.append(
                {
                    "title": document_payload.title,
                    "announcement_id": item.announcement_id,
                    "document_id": result["id"],
                    "chunks": result["chunks"],
                    "publish_date": document_payload.publish_date.isoformat()
                    if document_payload.publish_date
                    else None,
                    "source_url": source_url,
                    "pdf_url": content.pdf_url,
                    "doc_type": document_payload.doc_type,
                }
            )
        except EmbeddingError:
            _safe_rollback(db)
            raise
        except Exception as exc:
            _safe_rollback(db)
            failed.append(
                {
                    "title": item.title,
                    "announcement_id": item.announcement_id,
                    "error": str(exc),
                }
            )

    delete_pattern(cache_key("rag", "*"))
    delete_pattern(cache_key("rag-answer", "*"))
    delete_pattern(cache_key("fund", "report", fund_code))
    return {
        "fund_code": fund_code,
        "source": "eastmoney",
        "report_only": report_only,
        "pages_scanned": pages,
        "total_records": total_records,
        "discovered": [asdict(item) for item in discovered[:max_documents]],
        "ingested": ingested,
        "skipped": skipped,
        "failed": failed,
        "summary": {
            "discovered": len(discovered[:max_documents]),
            "ingested": len(ingested),
            "skipped": len(skipped),
            "failed": len(failed),
        },
    }
