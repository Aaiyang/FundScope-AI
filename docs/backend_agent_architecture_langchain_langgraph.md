# 后端 Agent 架构学习文档：严格 LangGraph + MCP + LangChain 工程化分层

> 适用项目：`fund_manager_agent`
>
> 当前状态：后端 Agent 已改造成 **LangGraph Workflow + MCP Tool Protocol + LangChain Model/Prompt/Embedding/Tool** 架构。LangGraph 负责编排，MCP 负责工具调用协议，LangChain 负责 ChatModel、Prompt、Embedding、标准 Tool 对象和入参校验，业务实现沉到服务/数据源/底层工具函数。

---

## 1. 一句话理解现在的架构

现在后端 Agent 是：

```text
FastAPI Router
  ↓
agents.graph.run_agent()
  ↓
LangGraph StateGraph
  ↓
Memory → Intent → Planner → 条件路由业务 Agent → Risk → Report → EvaluationMonitor → MemoryWrite
  ├─ Scheduler
  ├─ FundData
  ├─ Portfolio
  ├─ FundEstimate
  ├─ MarketNews
  ├─ NewsImpactAnalysis
  └─ RAG
  ↓
MCP Tool Runtime
  ↓
LangChain Tool Registry
  ↓
DB / RAG / 东方财富 / Redis / LangChain init_chat_model / LangChain Embeddings
  ↓
AgentTrace + AgentStep
  ↓
answer、used_agents、used_tools、sources、risk_flags
```

核心原则：

- LangGraph：负责“谁先执行、谁后执行、状态怎么流转”。
- MCP：负责“工具如何以协议形式列出和调用”。
- LangChain：负责“ChatModel、Prompt、Embedding、工具对象、Pydantic 入参校验和函数适配”。
- Service / Provider：负责“真正业务逻辑和外部数据源访问”。
- Agent Node：只做“读取 state → 调用 MCP Runtime → 写回 state”。

---

## 2. 当前工程目录

```text
background/app/
├── agents/
│   ├── graph.py             # LangGraph 唯一真实编排入口
│   ├── memory.py            # 短期会话记忆 + 长期用户记忆服务
│   ├── state.py             # AgentState、状态工具函数
│   ├── tracing.py           # AgentTrace / AgentStep 记录
│   ├── workflow.py          # 兼容旧 import，只转发 graph.py
│   └── nodes/
│       ├── intent.py        # IntentRecognitionAgent
│       ├── memory.py        # MemoryAgent / MemoryWriteAgent
│       ├── planner.py       # PlannerAgent
│       ├── scheduler.py     # SchedulerAgent
│       ├── fund_data.py     # FundDataAgent
│       ├── portfolio.py     # PortfolioAgent
│       ├── fund_estimate.py # FundEstimateAgent
│       ├── market_news.py   # MarketNewsAgent
│       ├── news_impact.py   # NewsImpactAnalysisAgent
│       ├── rag.py           # RAGResearchAgent
│       ├── risk.py          # RiskAgent
│       ├── report.py        # ReportAgent
│       ├── evaluation_monitor.py # EvaluationMonitorAgent
│       └── parsing.py       # 意图/基金代码/主题关键词解析
├── tools/
│   ├── mcp_runtime.py       # MCP tools/list、tools/call 协议运行时
│   ├── langchain_args.py    # LangChain Tool 的 Pydantic 参数 Schema
│   ├── langchain_registry.py # 标准 LangChain Tool 注册表
│   ├── langchain_tools.py   # 旧导入路径兼容导出
│   └── agent_tools.py       # 底层工具实现，供 LangChain Tool 包装
├── rag/                     # 文档切分、LangChain Embeddings、混合检索、问答
├── providers/               # 东方财富等外部数据源适配
├── routers/                 # FastAPI API 层
├── services.py              # 组合、持仓、基金详情等业务服务
├── estimation.py            # 基金/组合当日预估、误差回测
├── market_news_service.py   # 新闻摘要、持仓新闻、新闻影响分析
├── report_crawler.py        # 财报/公告抓取入库 RAG
└── llm.py                   # LangChain init_chat_model 客户端
```

---

## 3. LangGraph 工作流

文件：`background/app/agents/graph.py`

当前图：

```text
memory
  ↓
intent
  ↓
planner
  ↓
LangGraph conditional_edges
  ├─ scheduler       # 仅调度/自动任务问题进入
  ├─ fund_data       # 基金基础数据、净值、主题、股票行情
  ├─ portfolio       # 用户持仓、交易
  ├─ fund_estimate   # 基金/组合当日涨跌幅预估
  ├─ market_news     # 每日财经摘要、市场新闻
  ├─ news_impact     # 持仓相关新闻影响
  └─ rag             # 公告/季报/资料检索
  ↓
risk                 # 强制执行
  ↓
report               # 强制执行
  ↓
evaluation_monitor   # 强制执行，评估来源、合规、失败链路
  ↓
memory_write
  ↓
END
```

对应业务 Agent：

| 图节点 | Agent | 职责 |
|---|---|---|
| `memory` | MemoryAgent | 读取同 session 短期记忆、用户长期记忆 |
| `intent` | IntentRecognitionAgent | 识别用户意图、基金代码、主题、时间范围 |
| `planner` | PlannerAgent | 生成本轮需要执行的 Agent 计划 |
| `scheduler` | SchedulerAgent | 查询后台定时任务状态、运行记录 |
| `fund_data` | FundDataAgent | 调基金、净值、指数、主题、股票行情工具 |
| `portfolio` | PortfolioAgent | 调持仓、交易工具 |
| `fund_estimate` | FundEstimateAgent | 调基金/组合当日涨跌幅预估工具 |
| `market_news` | MarketNewsAgent | 调新闻搜索、每日财经摘要工具 |
| `news_impact` | NewsImpactAnalysisAgent | 按用户持仓检索相关新闻，支持 today 严格日期过滤并分析潜在影响 |
| `rag` | RAGResearchAgent | 调向量检索、公告、新闻工具 |
| `risk` | RiskAgent | 调组合风险工具，合并风险提示 |
| `report` | ReportAgent | 调大模型报告工具和合规检查工具 |
| `evaluation_monitor` | EvaluationMonitorAgent | 检查工具失败、RAG 来源缺失、免责声明和大模型失败 |
| `memory_write` | MemoryWriteAgent | 从本轮问题中沉淀用户长期记忆 |

工作流已接入 LangGraph checkpointer：

- 当前使用进程内 `InMemorySaver` / `MemorySaver`；
- `thread_id` 使用 `user_id:session_id`；
- checkpoint 用于 LangGraph 调试、状态快照和同进程短期线程状态；
- 真正跨重启的短期/长期记忆来自数据库表，不依赖进程内 checkpoint。

---

## 4. MCP 工具协议层

文件：`background/app/tools/mcp_runtime.py`

这是现在 Agent 调用工具的第一入口：

```python
runtime = build_mcp_runtime(user_id=state.get("user_id"))
result = runtime.invoke("FundInfoTool", fund_code="005827")
```

它提供两类能力：

1. `tools/list`：返回工具名称、描述、`inputSchema`；
2. `tools/call`：按 `{name, arguments}` 调用工具，返回：

```json
{
  "content": [
    {
      "type": "text",
      "text": "{...}"
    }
  ],
  "structuredContent": {},
  "isError": false
}
```

Agent 节点为了继续复用原来的业务结构，会使用 `runtime.invoke(...)` 取 `structuredContent`，但底层实际已经经过 MCP `tools/call`。

### 4.1 MCP HTTP 入口

文件：`background/app/routers/mcp.py`

当前支持：

| Method | 说明 |
|---|---|
| `initialize` | 返回协议版本、serverInfo、tools capability |
| `ping` | 健康检查 |
| `tools/list` | 返回 MCP 工具列表 |
| `tools/call` | 调用 MCP 工具 |

接口：

```text
POST /api/mcp
GET  /api/mcp/tools
```

调用示例：

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "FundInfoTool",
    "arguments": {
      "fund_code": "005827"
    }
  }
}
```

---

## 5. LangChain Tool 层

核心文件：

- `background/app/tools/langchain_args.py`
- `background/app/tools/langchain_registry.py`
- `background/app/tools/langchain_tools.py`（兼容旧导入，不再承载注册逻辑）

这是 MCP Runtime 下游的工具对象层。节点不再直接调用 `fund_info_tool()`、`holding_tool()` 这类普通函数；MCP Runtime 会调用 LangChain Registry：

```python
registry = build_tool_registry(user_id=state.get("user_id"))
result = registry.invoke("FundInfoTool", fund_code="005827")
```

工具注册基于 LangChain `tool(..., args_schema=...)`，最终产物是标准 LangChain Tool / BaseTool 对象。每个工具都有：

- 工具名；
- 描述；
- Pydantic 入参模型；
- 后端注入上下文，如 `user_id`；
- 统一返回结构：`{"tool": "...", "status": "...", "data": ...}`。

当前已注册工具：

| Tool | 用途 |
|---|---|
| FundInfoTool | 基金基础信息 |
| FundNavTool | 基金净值 |
| HoldingTool | 当前用户持仓 |
| TransactionTool | 买卖记录 |
| MarketIndexTool | 指数行情 |
| SectorTool | 东方财富热门主题 |
| StockQuoteTool | 重仓股/个股行情 |
| NewsSearchTool | 财经新闻 |
| DailyFinanceSummaryTool | 每日财经摘要 |
| NewsImpactTool | 持仓新闻影响 |
| AnnouncementSearchTool | 基金公告 |
| VectorSearchTool | RAG 向量检索 |
| PortfolioRiskTool | 组合风险 |
| FundEstimateTool | 基金当日涨跌幅估算 |
| ReportGenerateTool | 大模型报告生成 |
| ComplianceCheckTool | 输出合规检查 |

---

## 6. LangChain Model / Prompt / Embedding 层

### 6.1 ChatModel

文件：`background/app/llm.py`

大模型统一通过 LangChain `init_chat_model` 初始化：

```python
init_chat_model(
    settings.llm_model,
    model_provider="openai",
    api_key=settings.llm_api_key,
    base_url=settings.llm_base_url,
)
```

DeepSeek 当前按 OpenAI-compatible endpoint 接入，因此 `FUND_LLM_PROVIDER=deepseek` 时，LangChain provider 使用 `openai`。

### 6.2 Prompt

RAG 生成和 ReportAgent 都使用 LangChain `ChatPromptTemplate`：

- `background/app/rag/generator.py`
- `background/app/tools/agent_tools.py::ReportGenerateTool`

旧的项目内消息结构已删除。

### 6.3 Embeddings

文件：`background/app/rag/embeddings.py`

Embedding 统一使用 LangChain `Embeddings` 接口：

- Ollama：`langchain_ollama.OllamaEmbeddings`
- OpenAI-compatible：`langchain_openai.OpenAIEmbeddings`
- hashing：仅作为显式配置的本地测试 `Embeddings`，不会在 Ollama/远程服务失败时自动兜底

---

## 7. Memory 层

### 7.1 短期记忆

来源：`agent_traces`

规则：

- 按 `user_id + session_id` 读取最近 6 轮已完成对话；
- 注入 `state["memory_context"]["short_term"]`；
- 如果用户说“它 / 这个 / 继续 / 刚才”等指代词，且本轮没有基金代码，Intent Agent 会从短期记忆中补最近基金代码。

### 7.2 长期记忆

表：`user_memories`

当前记忆类型：

| memory_type | 说明 |
|---|---|
| `risk_preference` | 用户风险偏好，如保守、稳健、激进 |
| `investment_preference` | 用户投资周期偏好，如短线、长期、定投 |
| `watch_fund` | 用户近期关注的基金代码 |
| `watch_topic` | 用户关注的主题/赛道 |

长期记忆会保存文本，并尽量用当前 LangChain Embeddings 生成向量。若 embedding 服务失败：

- 文本记忆仍保存；
- `memory.errors` 会记录向量化失败；
- ReportAgent 必须明确说明记忆检索/向量化不完整；
- 不会自动切换到 hashing 或其它 embedding provider。

### 7.3 记忆接口

```text
GET    /api/agent/memories
DELETE /api/agent/memories/{memory_id}
```

---

## 8. AgentState

文件：`background/app/agents/state.py`

`AgentState` 是 LangGraph 节点之间传递的唯一状态对象：

```python
class AgentState(TypedDict, total=False):
    user_id: str
    session_id: str
    message: str
    trace_id: str
    memory_context: dict[str, Any]
    intent: str
    intent_result: dict[str, Any]
    task_plan: list[dict[str, Any]]
    agent_outputs: dict[str, Any]
    used_agents: list[str]
    used_tools: list[str]
    sources: list[dict[str, Any]]
    risk_flags: list[str]
    final: str
    generator: str
    generator_error: str
```

节点之间不要用全局变量传结果，都写入 `state["agent_outputs"]`。

---

## 9. Trace 记录

文件：`background/app/agents/tracing.py`

每个 Agent 节点执行后都会写入：

- `AgentTrace`：整轮对话；
- `AgentStep`：每个节点的输入、输出、工具名、耗时、错误。

这也是前端“智能问答页展示调用工具和来源”的数据基础。

---

## 10. 失败策略

这点是项目硬约束：

- 外部服务没启动，不允许擅自写模块替代。
- 行情、公告、新闻、RAG 查不到，必须显式返回失败或空结果。
- 大模型调用失败时，ReportAgent 必须明确返回“大模型调用失败”，不得用模板冒充智能回答。
- 非交易时间基金当日预估必须说明不可实时估算，不得拿上一交易日行情冒充实时预测。

---

## 11. 后续新增 Tool 的标准步骤

1. 在 `tools/agent_tools.py` 写底层实现，返回统一 dict。
2. 在 `tools/langchain_args.py` 新增 Pydantic Args。
3. 在 `tools/langchain_registry.py` 的 `LangChainToolRegistry._build_tools()` 里用 `langchain.tools.tool(..., args_schema=...)` 注册标准 LangChain Tool。
4. MCP Runtime 会自动从 LangChain Tool 生成 `inputSchema`。
5. 在对应 `agents/nodes/*.py` 里通过 `build_mcp_runtime(...).invoke()` 调用。
6. 更新 `docs/tool_architecture_mvp_protocol.md`。

---

## 12. 后续新增 Agent 的标准步骤

1. 在 `agents/nodes/` 新增节点文件。
2. 节点函数签名保持：`def xxx_node(state: AgentState) -> AgentState`。
3. 只通过 MCP Runtime 调用工具。
4. 在 `agents/graph.py` 添加 `graph.add_node()` 和 `graph.add_edge()`。
5. 在 `PlannerAgent` 中决定什么时候把该 Agent 加入 `task_plan`。
6. 在 `AgentStep` 中记录输入、输出、工具和错误。

---

## 13. 依赖

后端依赖已加入：

```text
langgraph==1.2.6
langchain>=1.0.0,<2.0.0
langchain-core>=1.0.0,<2.0.0
langchain-openai>=1.0.0,<2.0.0
langchain-ollama>=1.0.0,<2.0.0
```

如果启动时报 `LangChain Core 未安装`，在后端虚拟环境执行：

```powershell
pip install -r background/requirements.txt
```
