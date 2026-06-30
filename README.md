# FundScope AI — 多 Agent 智能基金分析系统

FundScope AI 是一个面向基金投研与个人组合管理场景的多 Agent + RAG 智能分析系统。项目使用 LangGraph 编排多个专业 Agent，通过 LangChain Tool / MCP 风格工具协议调用基金数据、行情、公告、新闻、向量检索、风险计算和报告生成工具，形成可追踪、可评估、可扩展的 AI Agent 工作流。

本项目定位为个人 Agent 开发展示项目，重点体现：

- LangGraph 多 Agent 工作流编排；
- LangChain Tool 工程化封装；
- MCP 风格工具调用协议；
- 基金公告/财报 RAG 检索；
- Agent Trace、监控与反馈闭环；
- 前后端完整产品化页面。

## 项目功能

- 基金持仓、交易记录、自选分组管理；
- 组合总览、收益统计、仓位集中度和风险提示；
- 基金净值同步、净值走势、指数对比和基金研究；
- 基金当日涨跌幅预估与组合今日预估盈亏；
- 东方财富基金公告/财报自动抓取并写入 RAG 知识库；
- RAG 检索、查询扩展、pgvector 候选召回、MMR 重排和检索质量评估；
- 财经新闻摘要、持仓相关新闻影响分析和重大公告提醒；
- AI 智能问答、结构化分析报告和合规免责声明；
- Agent Trace 执行链路、工具调用记录、RAG 来源和监控 Dashboard。

## Agent 架构

系统通过 LangGraph 编排以下 Agent：

- IntentRecognitionAgent：识别用户意图和关键信息；
- PlannerAgent：规划需要执行的 Agent 和工具；
- FundDataAgent：查询基金基础信息、净值、指数和重仓股行情；
- PortfolioAgent：分析用户持仓和交易记录；
- RAGResearchAgent：检索基金公告、财报和本地知识库；
- MarketNewsAgent / NewsImpactAnalysisAgent：分析财经新闻和持仓影响；
- FundEstimateAgent：估算基金当日涨跌幅和组合预估盈亏；
- RiskAgent：生成风险提示；
- ReportAgent：调用大模型生成结构化报告；
- EvaluationMonitorAgent：检查工具失败、RAG 来源、引用覆盖和合规风险。

## 技术栈

| 模块 | 技术 |
|---|---|
| 后端 | FastAPI、SQLAlchemy、Pydantic |
| Agent | LangGraph、LangChain Tool、MCP 风格工具协议 |
| RAG | LangChain Embeddings、Ollama、pgvector、MMR |
| 大模型 | DeepSeek OpenAI-compatible API |
| 数据库 | PostgreSQL、pgvector |
| 缓存/任务 | Redis、后台 Scheduler |
| 前端 | Vue 3、Vite、Axios、ECharts |
| 数据源 | 东方财富基金、公告、行情、新闻接口 |

## 当前页面

前端包含组合总览、持仓管理、交易记录、基金研究、自选分组、资讯影响、任务与提醒、RAG 文档库、AI 研究助手、Agent Trace 和 Agent 监控 Dashboard。

> 说明：系统输出仅用于学习研究和辅助分析，不构成投资建议。外部行情、公告、新闻、Embedding 和大模型服务不可用时，系统会明确返回失败原因，不使用假数据替代。

## 启动 Redis

Redis 当前运行在 `127.0.0.1:6379`。如服务尚未启动：

```powershell
.\start_redis.ps1
```

## 启动后端

```powershell
.\start_backend.ps1
```

后端地址：<http://127.0.0.1:8000>  
Swagger：<http://127.0.0.1:8000/docs>

同步所有持仓基金的最近三年正式净值：

```powershell
.\sync_market_data.ps1
```

## 启动前端

另开一个 PowerShell：

```powershell
.\start_frontend.ps1
```

前端地址：<http://127.0.0.1:5173>

演示账户：

```text
demo / demo123456
```

## 测试与构建

```powershell
.\test_backend.ps1
cd front_web
npm run build
```

后端环境固定使用：

```text
D:\python\env\fund_manager_agent_env
```

数据库、缓存配置与当前后端边界见 `background/ARCHITECTURE.md`、`docs/backend_agent_architecture_langchain_langgraph.md` 和 `docs/tool_architecture_mvp_protocol.md`。
