# 多 Agent 需求实现矩阵

> 更新时间：2026-06-30  
> 范围：对齐 `docs/multi_agent_fund_requirements.md` 中 3.1–3.10、4.x、5.1 的多 Agent 需求。

## 1. Agent 角色实现状态

| 需求角色 | 当前状态 | 代码位置 | 说明 |
|---|---|---|---|
| 3.1 用户意图识别 Agent | 已实现 | `background/app/agents/nodes/intent.py`、`parsing.py` | 支持基金代码、主题、股票关键词、时间范围、RAG/新闻/持仓/预估/调度需求识别；支持从短期记忆补全“这只/刚才”等指代基金。 |
| 3.2 基金数据查询 Agent | 已实现，数据深度持续扩展 | `background/app/agents/nodes/fund_data.py` | 通过 MCP 调用 `FundInfoTool`、`FundNavTool`、`MarketIndexTool`、`SectorTool`、`StockQuoteTool`；不再负责预估，避免职责混杂。基金经理历史、同类排名等能力取决于底层数据源是否已入库。 |
| 3.3 持仓分析 Agent | 已实现 | `background/app/agents/nodes/portfolio.py` | 通过 MCP 调用 `HoldingTool`、`TransactionTool`，只处理用户持仓和交易，不直接做预估。 |
| 3.4 市场新闻分析 Agent | 已实现 | `background/app/agents/nodes/market_news.py`、`news_impact.py` | 市场摘要由 `MarketNewsAgent` 处理，持仓相关新闻影响由 `NewsImpactAnalysisAgent` 处理，支持今日新闻严格过滤。 |
| 3.5 RAG 研究报告 Agent | 已实现并增强 | `background/app/agents/nodes/rag.py`、`background/app/rag/`、`report_crawler.py` | 支持公告/定期报告抓取、切分、LangChain Embedding、pgvector 候选召回、查询扩展、MMR 重排、检索诊断、来源返回；LLM 失败时显式失败，不回退模板。 |
| 3.6 基金涨跌幅预估 Agent | 本次补齐 | `background/app/agents/nodes/fund_estimate.py` | 独立 `FundEstimateAgent`，通过 `FundEstimateTool` 估算单基金或组合今日涨跌幅；非交易时段/行情不可用时显式返回不可估算，不使用上一交易日数据冒充实时预测。 |
| 3.7 风险提示 Agent | 已实现并增强 | `background/app/agents/nodes/risk.py` | 通过 `PortfolioRiskTool` 生成风险提示，并合并新闻影响和预估失败风险。 |
| 3.8 报告生成 Agent | 已实现 | `background/app/agents/nodes/report.py` | 通过 `ReportGenerateTool` 调用 LangChain ChatModel，通过 `ComplianceCheckTool` 做合规检查；大模型失败时明确返回失败原因。 |
| 3.9 任务调度 Agent | 本次接入 Agent 层 | `background/app/agents/nodes/scheduler.py`、`background/app/scheduler.py` | 后台任务服务已存在；现在补充 `SchedulerAgent`，可在智能问答中查询调度状态和最近运行记录。 |
| 3.10 Agent 评估与监控 Agent | 本次补齐 | `background/app/agents/nodes/evaluation_monitor.py`、`routers/agents.py` | 每轮回答后检查免责声明、直接买卖建议、RAG 来源缺失、工具失败、大模型失败；提供 `/api/agent/monitor/summary` 汇总。 |

## 2. 重点场景实现状态

| 场景 | 当前状态 | 执行链路 |
|---|---|---|
| 4.1 单只基金深度分析 | 已实现 | `Intent → Planner → FundData → RAG/MarketNews(按意图) → Risk → Report → EvaluationMonitor` |
| 4.2 用户持仓组合诊断 | 已实现 | `Intent → Planner → Portfolio → Risk → Report → EvaluationMonitor` |
| 4.3 今日预估盈亏分析 | 本次补齐 Agent 边界 | `Intent → Planner → Portfolio → FundEstimate → Risk → Report → EvaluationMonitor` |
| 4.4 持仓相关新闻关联分析 | 已实现 | `Intent → Planner → Portfolio → NewsImpact → RAG → Risk → Report → EvaluationMonitor` |
| 4.5 自然语言基金问答 | 已实现基础链路 | `Intent → Planner → FundData/RAG/News/Portfolio(按意图) → Risk → Report → EvaluationMonitor` |

## 3. LangGraph 需求实现状态

| 技术要求 | 当前状态 | 说明 |
|---|---|---|
| 每个 Agent 节点职责清晰 | 已实现 | 预估已从 FundData/Portfolio 拆成独立 `FundEstimateAgent`。 |
| 条件分支 | 本次补齐 | `background/app/agents/graph.py` 使用 `add_conditional_edges`，按 Planner 结果跳过不需要的业务节点。 |
| 多轮状态传递 | 已实现 | `AgentState` + LangGraph checkpointer + 数据库短期/长期记忆。 |
| 失败重试 | 部分实现 | 定时任务和部分外部数据源有重试/失败记录；Agent 图内通用重试策略后续可继续增强。 |
| 中间结果缓存 | 部分实现 | Redis/数据库缓存用于行情、RAG、快照等；Agent State 内保存本轮中间结果。 |
| 人工确认节点 | 未启用 | 当前写操作仍通过前端表单弹窗确认；LangGraph 人工确认节点保留为后续增强项。 |
| 执行链路可视化 | 已实现 | `AgentTrace` / `AgentStep` + `GET /api/agent/traces/{trace_id}` + LangGraph Studio 图。 |
| 监控与评估 | 已实现并增强 | `EvaluationMonitorAgent` + `GET /api/agent/monitor/summary`，检查工具失败、大模型失败、RAG 无来源、弱召回和缺少引用。 |

## 4. 前端闭环实现状态

| 页面 / 功能 | 当前状态 | 说明 |
|---|---|---|
| AI 研究助手 | 已实现 | 支持多 Agent 问答、执行链路、工具目录、RAG 来源、风险提示和回答反馈。 |
| Agent Trace | 已实现 | 支持查看 Trace 步骤、工具调用、失败原因、RAG 来源和用户反馈记录。 |
| Agent 监控 Dashboard | 已实现 | 支持最近 50/100/200/500 条 Trace 统计、Agent/Tool 调用排行、LLM 失败、RAG 空来源、反馈均分和失败链路跳转。 |
| 任务与提醒中心 | 已实现 | 支持查看 Scheduler 状态、运行记录、手动触发任务、查看/标记通知。 |
| RAG 文档库 | 已实现并增强 | 支持查看 Embedding/pgvector 状态、批量抓取基金报告、手动入库、文档列表、检索测试、检索质量评估、查询扩展/MMR/候选来源诊断。 |
| 组合总览 | 已增强 | 展示预估收益、实际净值日期、当日涨幅日期、收益贡献、最大拖累和仓位 HHI 集中度。 |

## 5. 当前仍属于“数据源深度增强”的能力

以下不是架构缺失，而是需要继续扩充真实数据源或业务算法：

- 基金经理历史管理产品和完整过往业绩；
- 同类基金排名、全市场对比；
- 更精确的全市场批量最大回撤、波动率、夏普比率计算与持久化；
- 更高精度的基金当日估算误差修正模型；
- 新闻影响强度从规则初筛升级为模型打分；
- RAG 答案忠实度自动评分和模型级 reranker；
- LangGraph 人工确认节点，例如高风险操作前中断等待用户确认。

## 6. 当前实际主图

```text
MemoryAgent
  ↓
IntentRecognitionAgent
  ↓
PlannerAgent
  ↓
LangGraph conditional_edges
  ├─ SchedulerAgent
  ├─ FundDataAgent
  ├─ PortfolioAgent
  ├─ FundEstimateAgent
  ├─ MarketNewsAgent
  ├─ NewsImpactAnalysisAgent
  └─ RAGResearchAgent
  ↓
RiskAgent
  ↓
ReportAgent
  ↓
EvaluationMonitorAgent
  ↓
MemoryWriteAgent
```

实际是否执行某个业务 Agent，由 `PlannerAgent` 的 `task_plan` 决定；未被规划的业务节点会被 LangGraph 条件路由跳过。
