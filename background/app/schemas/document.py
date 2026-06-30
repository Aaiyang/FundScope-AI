from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class DocumentCreate(BaseModel):
    fund_code: str | None = None
    title: str = Field(min_length=2, max_length=255)
    doc_type: str = "research"
    publish_date: date | None = None
    source_url: str = ""
    content: str = Field(min_length=10)


class RAGSearchRequest(BaseModel):
    query: str = Field(min_length=2)
    fund_code: str | None = None
    doc_types: list[str] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)


class RAGAnswerRequest(BaseModel):
    query: str = Field(min_length=2)
    fund_code: str | None = None
    doc_types: list[str] = Field(default_factory=list)
    top_k: int = Field(default=6, ge=1, le=12)
    include_sources: bool = True


class RAGEvaluateRequest(BaseModel):
    query: str = Field(min_length=2)
    fund_code: str | None = None
    doc_types: list[str] = Field(default_factory=list)
    top_k: int = Field(default=6, ge=1, le=20)
    expected_keywords: list[str] = Field(default_factory=list)


class FundReportCrawlRequest(BaseModel):
    fund_code: str = Field(pattern=r"^\d{6}$")
    pages: int = Field(default=2, ge=1, le=20)
    per_page: int = Field(default=20, ge=1, le=100)
    max_documents: int = Field(default=5, ge=1, le=50)
    report_only: bool = True
    force_refresh: bool = False
    source_provider: str = "eastmoney"


class FundReportBatchCrawlRequest(BaseModel):
    fund_codes: list[str] = Field(default_factory=list)
    watchlist_group_id: str | None = None
    pages: int = Field(default=2, ge=1, le=20)
    per_page: int = Field(default=20, ge=1, le=100)
    max_documents_per_fund: int = Field(default=3, ge=1, le=20)
    report_only: bool = True
    force_refresh: bool = False
    source_provider: str = "eastmoney"
