from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from ..database import SessionLocal
from .agent_tools import (
    TOOL_CATALOG,
    announcement_search_tool,
    compliance_check_tool,
    daily_finance_summary_tool,
    fund_estimate_tool,
    fund_info_tool,
    fund_nav_tool,
    holding_tool,
    market_index_tool,
    news_impact_tool,
    news_search_tool,
    portfolio_risk_tool,
    report_generate_tool,
    sector_tool,
    stock_quote_tool,
    tool_catalog,
    transaction_tool,
    vector_search_tool,
)
from .langchain_args import (
    AnnouncementSearchArgs,
    ComplianceCheckArgs,
    DailyFinanceSummaryArgs,
    FundCodeArgs,
    FundEstimateArgs,
    FundNavArgs,
    HoldingArgs,
    MarketIndexArgs,
    NewsImpactArgs,
    NewsSearchArgs,
    PortfolioRiskArgs,
    ReportGenerateArgs,
    SectorArgs,
    StockQuoteArgs,
    TransactionArgs,
    VectorSearchArgs,
)

try:
    from langchain.tools import tool as langchain_tool
except Exception as exc:  # pragma: no cover - 运行环境未安装依赖时给出清晰错误
    langchain_tool = None  # type: ignore[assignment]
    _LANGCHAIN_TOOLS_IMPORT_ERROR: Exception | None = exc
else:
    _LANGCHAIN_TOOLS_IMPORT_ERROR = None


@dataclass(frozen=True)
class ToolRuntimeContext:
    """Runtime context injected by backend, not by the LLM."""

    user_id: str | None = None


class LangChainToolRegistry:
    """Project-wide LangChain tools registry.

    The registry returns standard LangChain BaseTool objects created through
    ``langchain.tools.tool(..., args_schema=...)``. Agent nodes should access
    tools through MCP Runtime; this registry is the bridge from MCP to the
    underlying business implementation functions in ``agent_tools.py``.
    """

    def __init__(self, context: ToolRuntimeContext | None = None) -> None:
        _require_langchain_tools()
        self.context = context or ToolRuntimeContext()
        self._tools = {tool.name: tool for tool in self._build_tools()}

    @property
    def tools(self) -> list[Any]:
        return list(self._tools.values())

    def get(self, name: str) -> Any:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise KeyError(f"LangChain 工具未注册：{name}") from exc

    def invoke(self, name: str, **kwargs: Any) -> dict[str, Any]:
        result = self.get(name).invoke(kwargs)
        if isinstance(result, dict):
            return result
        return {"tool": name, "status": "success", "data": result}

    def _require_user_id(self, tool_name: str) -> str:
        if not self.context.user_id:
            raise RuntimeError(f"{tool_name} 需要后端注入 user_id，但当前上下文为空")
        return self.context.user_id

    def _build_tools(self) -> list[Any]:
        return [
            _make_tool(
                name="FundInfoTool",
                description="查询基金基础信息、基准、样本收益和风险指标。",
                args_schema=FundCodeArgs,
                func=lambda fund_code: _with_db(lambda db: fund_info_tool(db, fund_code)),
            ),
            _make_tool(
                name="FundNavTool",
                description="查询基金历史净值序列和最新净值。",
                args_schema=FundNavArgs,
                func=lambda fund_code, limit=60: _with_db(lambda db: fund_nav_tool(db, fund_code, limit=limit)),
            ),
            _make_tool(
                name="HoldingTool",
                description="查询当前用户组合和持仓；user_id 由后端上下文注入。",
                args_schema=HoldingArgs,
                func=lambda portfolio_id=None: _with_db(
                    lambda db: holding_tool(db, self._require_user_id("HoldingTool"), portfolio_id=portfolio_id)
                ),
            ),
            _make_tool(
                name="TransactionTool",
                description="查询当前用户买入卖出记录；user_id 由后端上下文注入。",
                args_schema=TransactionArgs,
                func=lambda portfolio_id=None, fund_code=None, limit=50: _with_db(
                    lambda db: transaction_tool(
                        db,
                        self._require_user_id("TransactionTool"),
                        portfolio_id=portfolio_id,
                        fund_code=fund_code,
                        limit=limit,
                    )
                ),
            ),
            _make_tool(
                name="MarketIndexTool",
                description="查询市场指数行情。",
                args_schema=MarketIndexArgs,
                func=lambda index_code: market_index_tool(index_code),
            ),
            _make_tool(
                name="SectorTool",
                description="查询东方财富热门主题行情和主题基金。",
                args_schema=SectorArgs,
                func=lambda sector_name, period=None: sector_tool(sector_name, period=period),
            ),
            _make_tool(
                name="StockQuoteTool",
                description="查询股票行情；也可根据基金代码查询基金重仓股行情。",
                args_schema=StockQuoteArgs,
                func=lambda stock_codes=None, fund_code=None: stock_quote_tool(stock_codes, fund_code=fund_code),
            ),
            _make_tool(
                name="NewsSearchTool",
                description="查询财经新闻。",
                args_schema=NewsSearchArgs,
                func=lambda query, limit=8, time_range=None, strict_time=False: news_search_tool(
                    query,
                    limit=limit,
                    time_range=time_range,
                    strict_time=strict_time,
                ),
            ),
            _make_tool(
                name="DailyFinanceSummaryTool",
                description="生成每日财经摘要。",
                args_schema=DailyFinanceSummaryArgs,
                func=lambda limit_per_keyword=3, time_range="today", strict_time=True: daily_finance_summary_tool(
                    limit_per_keyword=limit_per_keyword,
                    time_range=time_range,
                    strict_time=strict_time,
                ),
            ),
            _make_tool(
                name="NewsImpactTool",
                description="分析当前用户持仓相关新闻影响；user_id 由后端上下文注入。",
                args_schema=NewsImpactArgs,
                func=lambda portfolio_id=None, limit_per_holding=4, time_range=None, strict_time=False: _with_db(
                    lambda db: news_impact_tool(
                        db,
                        self._require_user_id("NewsImpactTool"),
                        portfolio_id=portfolio_id,
                        limit_per_holding=limit_per_holding,
                        time_range=time_range,
                        strict_time=strict_time,
                    )
                ),
            ),
            _make_tool(
                name="AnnouncementSearchTool",
                description="查询基金公告、季报、半年报、年报。",
                args_schema=AnnouncementSearchArgs,
                func=lambda fund_code, report_only=False, limit=6: announcement_search_tool(
                    fund_code,
                    report_only=report_only,
                    limit=limit,
                ),
            ),
            _make_tool(
                name="VectorSearchTool",
                description="执行 RAG 向量检索。",
                args_schema=VectorSearchArgs,
                func=lambda query, fund_code=None, doc_types=None, top_k=6: _with_db(
                    lambda db: vector_search_tool(
                        db,
                        query=query,
                        fund_code=fund_code,
                        doc_types=doc_types,
                        top_k=top_k,
                    ),
                    commit=True,
                ),
            ),
            _make_tool(
                name="PortfolioRiskTool",
                description="根据持仓、交易、基金数据和 RAG 来源计算组合风险。",
                args_schema=PortfolioRiskArgs,
                func=lambda holding_result=None, transaction_result=None, fund_results=None, vector_result=None, intent="": portfolio_risk_tool(
                    holding_result=holding_result,
                    transaction_result=transaction_result,
                    fund_results=fund_results,
                    vector_result=vector_result,
                    intent=intent,
                ),
            ),
            _make_tool(
                name="FundEstimateTool",
                description="估算基金当日涨跌幅；非交易时间或数据不足时必须返回明确失败/不可估算原因。",
                args_schema=FundEstimateArgs,
                func=lambda fund_code, shares=None: _with_db(lambda db: fund_estimate_tool(db, fund_code, shares=shares)),
            ),
            _make_tool(
                name="ReportGenerateTool",
                description="调用配置的大模型生成最终分析报告；失败时必须显式失败，不允许模板替代。",
                args_schema=ReportGenerateArgs,
                func=lambda context: report_generate_tool(context),
            ),
            _make_tool(
                name="ComplianceCheckTool",
                description="检查最终输出的投资合规风险提示。",
                args_schema=ComplianceCheckArgs,
                func=lambda answer: compliance_check_tool(answer),
            ),
        ]


def _require_langchain_tools() -> None:
    if langchain_tool is None:
        raise RuntimeError(
            "LangChain tools 依赖不可用，无法启动规范 LangChain Tool 架构。"
            "请在后端虚拟环境执行：pip install -r background/requirements.txt。"
            f" 原始错误：{_LANGCHAIN_TOOLS_IMPORT_ERROR}"
        )


def _make_tool(*, name: str, description: str, args_schema: type[BaseModel], func: Any) -> Any:
    """Create a standard LangChain BaseTool with explicit Pydantic args."""

    _require_langchain_tools()
    assert langchain_tool is not None
    return langchain_tool(name, args_schema=args_schema, description=description)(func)


def _with_db(callable_: Any, *, commit: bool = False) -> dict[str, Any]:
    with SessionLocal() as db:
        result = callable_(db)
        if commit:
            db.commit()
        return result


def build_tool_registry(user_id: str | None = None) -> LangChainToolRegistry:
    return LangChainToolRegistry(ToolRuntimeContext(user_id=user_id))


def build_langchain_tools(user_id: str | None = None) -> list[Any]:
    return build_tool_registry(user_id=user_id).tools


def langchain_tool_catalog() -> list[dict[str, str]]:
    """Return tool metadata compatible with the previous catalog API."""

    return tool_catalog()


__all__ = [
    "TOOL_CATALOG",
    "LangChainToolRegistry",
    "ToolRuntimeContext",
    "build_tool_registry",
    "build_langchain_tools",
    "langchain_tool_catalog",
]
