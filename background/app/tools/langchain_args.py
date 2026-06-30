from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ToolArgs(BaseModel):
    """Base class for all LangChain tool argument schemas."""

    model_config = ConfigDict(extra="forbid")


class FundCodeArgs(ToolArgs):
    fund_code: str = Field(..., description="6位基金代码")


class FundNavArgs(ToolArgs):
    fund_code: str = Field(..., description="6位基金代码")
    limit: int = Field(default=60, ge=1, le=500, description="返回净值点数量")


class HoldingArgs(ToolArgs):
    portfolio_id: str | None = Field(default=None, description="组合ID；为空时使用当前用户第一个组合")


class TransactionArgs(ToolArgs):
    portfolio_id: str | None = Field(default=None, description="组合ID；为空时使用当前用户第一个组合")
    fund_code: str | None = Field(default=None, description="基金代码过滤")
    limit: int = Field(default=50, ge=1, le=500, description="返回交易记录数量")


class MarketIndexArgs(ToolArgs):
    index_code: str = Field(..., description="指数代码或别名，如 000300/csi300/沪深300")


class SectorArgs(ToolArgs):
    sector_name: str = Field(..., description="东方财富热门主题名称，如 CPO、机器人、创新药")
    period: str | None = Field(default=None, description="周期：D/W/M/Q/Y，可为空")


class StockQuoteArgs(ToolArgs):
    stock_codes: list[str] | None = Field(default=None, description="股票代码或名称列表")
    fund_code: str | None = Field(default=None, description="基金代码；用于查询基金重仓股行情")


class NewsSearchArgs(ToolArgs):
    query: str = Field(..., description="新闻搜索关键词")
    limit: int = Field(default=8, ge=1, le=30, description="返回新闻条数")
    time_range: str | None = Field(
        default=None,
        description="新闻日期范围：today/recent_3_days/recent_7_days/recent_1_month/unspecified",
    )
    strict_time: bool = Field(default=False, description="是否严格丢弃不在日期范围内或缺少日期的新闻")


class DailyFinanceSummaryArgs(ToolArgs):
    limit_per_keyword: int = Field(default=3, ge=1, le=10, description="每个关键词返回新闻条数")
    time_range: str | None = Field(default="today", description="新闻日期范围，默认 today")
    strict_time: bool = Field(default=True, description="是否严格按日期范围过滤")


class NewsImpactArgs(ToolArgs):
    portfolio_id: str | None = Field(default=None, description="组合ID；为空时使用当前用户第一个组合")
    limit_per_holding: int = Field(default=4, ge=1, le=10, description="每个持仓关联新闻条数")
    time_range: str | None = Field(
        default=None,
        description="新闻日期范围：today/recent_3_days/recent_7_days/recent_1_month/unspecified",
    )
    strict_time: bool = Field(default=False, description="是否严格丢弃不在日期范围内或缺少日期的新闻")


class AnnouncementSearchArgs(ToolArgs):
    fund_code: str = Field(..., description="6位基金代码")
    report_only: bool = Field(default=False, description="是否只搜索定期报告/财报公告")
    limit: int = Field(default=6, ge=1, le=50, description="返回公告条数")


class VectorSearchArgs(ToolArgs):
    query: str = Field(..., description="RAG 检索问题")
    fund_code: str | None = Field(default=None, description="基金代码过滤")
    doc_types: list[str] | None = Field(default=None, description="文档类型过滤")
    top_k: int = Field(default=6, ge=1, le=20, description="返回片段数量")


class PortfolioRiskArgs(ToolArgs):
    holding_result: dict[str, Any] | None = Field(default=None, description="HoldingTool 输出")
    transaction_result: dict[str, Any] | None = Field(default=None, description="TransactionTool 输出")
    fund_results: list[dict[str, Any]] | None = Field(default=None, description="FundInfoTool 输出列表")
    vector_result: dict[str, Any] | None = Field(default=None, description="VectorSearchTool 输出")
    intent: str = Field(default="", description="当前意图")


class FundEstimateArgs(ToolArgs):
    fund_code: str = Field(..., description="6位基金代码")
    shares: float | None = Field(default=None, description="可选持有份额，用于估算盈亏金额")


class ReportGenerateArgs(ToolArgs):
    context: dict[str, Any] = Field(..., description="多 Agent 汇总上下文")


class ComplianceCheckArgs(ToolArgs):
    answer: str = Field(..., description="待合规检查的回答")


__all__ = [
    "ToolArgs",
    "FundCodeArgs",
    "FundNavArgs",
    "HoldingArgs",
    "TransactionArgs",
    "MarketIndexArgs",
    "SectorArgs",
    "StockQuoteArgs",
    "NewsSearchArgs",
    "DailyFinanceSummaryArgs",
    "NewsImpactArgs",
    "AnnouncementSearchArgs",
    "VectorSearchArgs",
    "PortfolioRiskArgs",
    "FundEstimateArgs",
    "ReportGenerateArgs",
    "ComplianceCheckArgs",
]
