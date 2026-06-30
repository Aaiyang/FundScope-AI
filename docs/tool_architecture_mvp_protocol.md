# 多 Agent 工具架构 MCP 协议

> 协议版本：MCP-Tool-Protocol v0.2  
> 适用范围：当前基金管理多 Agent 后端工具层、MCP 工具协议层、Agent 编排层、前端 Trace 展示  
> 当前目标：工具调用统一采用 MCP `tools/list` / `tools/call` 形态，同时使用标准 LangChain Tool / BaseTool 做入参校验和工具对象管理，使用 LangChain `init_chat_model` / `ChatPromptTemplate` / `Embeddings` 作为模型、提示词和向量接口。

---

## 1. 协议目标

本协议用于统一当前项目中 Agent 调用工具的最小可用规范。

MVP 阶段不追求复杂的插件系统，而是先确保：

1. 每个工具职责单一；
2. 每个工具输入输出结构稳定；
3. 每个工具调用必须进入 Agent Trace；
4. 工具失败必须显式返回失败原因；
5. 外部真实数据源不可用时，不允许擅自伪造数据或切换到未授权替代模块；
6. 大模型不可用时，不允许回退模板冒充智能回答；
7. 预留工具必须标记为 `reserved`，不得被当作已实现能力使用。

---

## 2. 当前代码位置

| 层级 | 文件 | 说明 |
|---|---|---|
| MCP 工具运行时 | `background/app/tools/mcp_runtime.py` | MCP `tools/list` / `tools/call` 协议运行时 |
| LangChain 参数 Schema | `background/app/tools/langchain_args.py` | 所有工具的 Pydantic Args，统一 `extra=forbid` |
| LangChain 工具注册 | `background/app/tools/langchain_registry.py` | 使用 `langchain.tools.tool(..., args_schema=...)` 构建标准 LangChain Tool，由 MCP Runtime 调用 |
| LangChain 兼容导出 | `background/app/tools/langchain_tools.py` | 旧导入路径兼容层，新代码不再直接依赖 |
| 底层工具实现 | `background/app/tools/agent_tools.py` | 具体业务实现，供 LangChain Tool 包装 |
| 大模型入口 | `background/app/llm.py` | LangChain `init_chat_model` |
| RAG Prompt | `background/app/rag/generator.py` | LangChain `ChatPromptTemplate` |
| Embedding 入口 | `background/app/rag/embeddings.py` | LangChain `Embeddings` / `OllamaEmbeddings` / `OpenAIEmbeddings` |
| 工具导出 | `background/app/tools/__init__.py` | 对 Agent 层暴露 MCP Runtime |
| Agent 编排 | `background/app/agents/graph.py` | LangGraph 图编排入口 |
| Agent 节点 | `background/app/agents/nodes/` | 各 Agent 节点，只通过 MCP Runtime 调用工具 |
| Trace 记录 | `background/app/agents/tracing.py` | Agent Trace / Step 记录 |
| MCP HTTP 路由 | `background/app/routers/mcp.py` | `POST /api/mcp`、`GET /api/mcp/tools` |
| 工具目录接口 | `background/app/routers/agents.py` | `GET /api/agent/tools` |
| Agent 对话接口 | `background/app/routers/agents.py` | `POST /api/agent/chat` |
| Trace 查询接口 | `background/app/routers/agents.py` | `GET /api/agent/traces/{trace_id}` |
| Agent 监控接口 | `background/app/routers/agents.py` | `GET /api/agent/monitor/summary`、`GET /api/agent/graph` |

---

## 3. MVP 工具目录协议

### 3.1 工具注册结构

每个工具必须注册为一个 `ToolSpec`：

```json
{
  "name": "FundInfoTool",
  "description": "查询基金基础信息",
  "status": "available"
}
```

字段说明：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| name | string | 是 | 工具唯一名称，使用 PascalCase |
| description | string | 是 | 给前端和 Agent 看的简短说明 |
| status | string | 是 | `available` / `reserved` / `disabled` |

### 3.2 工具状态

| 状态 | 含义 | Agent 是否可调用 |
|---|---|---|
| available | 已实现，可被 Agent 调用 | 是 |
| reserved | 已规划但未实现或未启用 | 否，除非只是返回预留说明 |
| disabled | 临时禁用 | 否 |

### 3.3 当前 MVP 工具清单

| 工具名 | 功能 | 当前状态 | MVP 数据源 / 说明 |
|---|---|---|---|
| FundInfoTool | 查询基金基础信息 | available | 本地数据库 + 已同步基金画像 |
| FundNavTool | 查询基金净值 | available | 本地数据库净值表 |
| HoldingTool | 查询用户持仓 | available | 本地数据库，按当前用户鉴权 |
| TransactionTool | 查询买入卖出记录 | available | 本地数据库，按当前用户鉴权 |
| MarketIndexTool | 查询指数行情 | available | 新浪指数行情 |
| SectorTool | 查询东方财富热门主题行情 | available | 东方财富“主题基金-热门主题”接口 |
| StockQuoteTool | 查询重仓股/个股行情 | available | 东方财富基金重仓股代码 + 东方财富实时行情 |
| NewsSearchTool | 查询财经新闻 | available | 东方财富关键词新闻搜索 |
| DailyFinanceSummaryTool | 生成每日财经摘要 | available | 东方财富关键词新闻聚合 |
| NewsImpactTool | 分析持仓相关新闻影响 | available | 用户持仓 + 新闻检索 + 日期过滤 + 规则初筛 |
| AnnouncementSearchTool | 查询基金公告 | available | 东方财富基金公告 |
| VectorSearchTool | 执行 RAG 向量检索 | available | PostgreSQL + pgvector |
| PortfolioRiskTool | 计算组合风险 | available | 工具结果 + 基础风险规则 |
| FundEstimateTool | 估算基金当日涨跌幅 | available | 交易时段基于公开重仓股权重与实时行情估算；休市不预测，正式净值已更新时切换为实际当日收益 |
| ReportGenerateTool | 生成分析报告 | available | 当前配置的大模型 |
| ComplianceCheckTool | 检查输出合规性 | available | 规则检查 + 免责声明 |

---

## 4. MVP 工具调用协议

MVP 阶段工具以 MCP `tools/call` 形态被 Agent 节点调用，并提供受登录鉴权保护的 HTTP JSON-RPC 调试入口。

底层 Python 函数仍保留在 `agent_tools.py`，但它们已经不再作为 Agent 节点的直接调用协议；节点必须通过 `build_mcp_runtime(...).invoke(...)` 进入工具层。

逻辑协议如下：

```json
{
  "caller": {
    "agent": "FundDataAgent",
    "trace_id": "string"
  },
  "tool": "FundInfoTool",
  "input": {
    "fund_code": "005827"
  },
  "context": {
    "user_id": "string",
    "session_id": "string"
  }
}
```

当前代码由 `MCPToolRuntime` 负责协议封装，由 `LangChainToolRegistry` 和 Pydantic Args 完成工具入参校验；Agent Trace 必须能还原：

新闻类工具支持 `time_range` / `strict_time`：

- `time_range=today` 表示只保留当天新闻；
- `strict_time=true` 表示缺少日期或不在日期范围内的新闻会被丢弃；
- 如果严格过滤后 `news_count=0`，系统必须明确说明“指定日期范围内未检索到相关新闻”，不得使用旧新闻冒充今日新闻。

- 哪个 Agent 调用了哪个工具；
- 输入是什么；
- 输出是什么；
- 是否失败；
- 耗时多少；
- 最终回答是否使用了该结果。

---

## 5. MVP 工具返回协议

### 5.1 成功返回

所有工具成功时必须返回：

```json
{
  "tool": "FundInfoTool",
  "status": "success",
  "data": {}
}
```

MCP `tools/call` 外层返回：

```json
{
  "content": [
    {
      "type": "text",
      "text": "{\"tool\":\"FundInfoTool\",\"status\":\"success\",\"data\":{}}"
    }
  ],
  "structuredContent": {
    "tool": "FundInfoTool",
    "status": "success",
    "data": {}
  },
  "isError": false
}
```

### 5.2 失败返回

工具失败时必须返回：

```json
{
  "tool": "FundInfoTool",
  "status": "failed",
  "error": "失败原因"
}
```

失败时禁止：

- 返回演示数据冒充真实数据；
- 自动切换到未声明的数据源；
- 编造行情、公告、新闻、RAG 来源；
- 把失败吞掉后继续生成确定性结论。

### 5.3 空结果返回

外部接口正常响应，但没有匹配结果时使用：

```json
{
  "tool": "SectorTool",
  "status": "empty",
  "keyword": "纳斯达克",
  "error": "未匹配到东方财富主题基金热门主题代码"
}
```

`empty` 不是系统错误，但 Report Agent 必须在回答中说明资料不足或未匹配。

### 5.4 当日估算返回

`FundEstimateTool` 已在 MVP 协议中启用。交易时段可返回实时重仓股加权估算；休市或实时行情不可用时必须返回不可估算，不得回退到上一交易日行情。

```json
{
  "tool": "FundEstimateTool",
  "status": "success",
  "data": {
    "fund_code": "005827",
    "fund_name": "示例基金",
    "available": false,
    "is_estimate": true,
    "estimate_status": "weekend_closed",
    "estimate_date": "2026-06-27",
    "estimated_return": null,
    "estimated_profit": null,
    "daily_return_date": "2026-06-26",
    "notice": "今天是周末，A 股休市，不能进行实时当日涨跌幅估算。"
  }
}
```

### 5.5 跳过返回

Agent 未被 Planner 分配任务时，Agent 节点可返回：

```json
{
  "agent": "RAGResearchAgent",
  "status": "skipped",
  "reason": "Planner 未分配 RAG 检索任务"
}
```

---

## 6. 统一状态码

| 状态 | 使用对象 | 含义 |
|---|---|---|
| success | Tool / Agent | 调用成功，有可用结果 |
| partial | Agent | 部分工具失败或空结果，但仍可继续 |
| failed | Tool / Agent | 调用失败，需要明确原因 |
| empty | Tool / Agent | 数据源正常，但无匹配数据 |
| reserved | Tool | 已预留，未启用 |
| skipped | Agent | Planner 未分配该任务 |
| llm_failed | ReportAgent | 工具链完成，但大模型生成失败 |

---

## 7. Agent 与工具调用边界

### 7.1 MemoryAgent

职责：

- 读取同一 `user_id + session_id` 的最近对话作为短期记忆；
- 检索 `user_memories` 作为长期记忆；
- 将记忆上下文写入 `state.memory_context`；
- 如果长期记忆向量检索失败，必须写入 `memory.errors`。

禁止：

- 编造用户偏好；
- 在 embedding 失败时自动切换 provider；
- 把用户记忆当作行情、公告或 RAG 事实来源。

### 7.2 IntentRecognitionAgent

职责：

- 识别意图；
- 提取基金代码；
- 提取时间范围；
- 提取热门主题关键词；
- 提取股票/重仓股关键词。

禁止：

- 直接生成最终投资结论；
- 直接调用外部数据源。

### 7.3 PlannerAgent

职责：

- 生成任务计划；
- 决定哪些 Agent 需要执行。

禁止：

- 直接修改用户数据；
- 直接调用工具。

### 7.4 FundDataAgent

允许调用：

- FundInfoTool；
- FundNavTool；
- MarketIndexTool；
- SectorTool；
- StockQuoteTool。

MVP 规则：

- 有基金代码时，优先查询基金基础信息和净值；
- 有热门主题关键词时，调用 SectorTool；
- 用户问“重仓股行情 / 前十大持仓 / 股票行情”且有基金代码时，StockQuoteTool 必须按基金代码查询重仓股行情；
- 如果主题没有匹配结果，返回 `empty`，不得改查指数作为替代。

### 7.5 PortfolioAgent

允许调用：

- HoldingTool；
- TransactionTool。

MVP 规则：

- 所有用户持仓数据必须按 `current_user.id` 鉴权；
- 不允许读取其他用户组合；
- MVP 阶段 Agent 不自动新增、修改、删除用户持仓，写操作仍由前端表单确认。

### 7.6 FundEstimateAgent

允许调用：

- HoldingTool；
- FundEstimateTool。

MVP 规则：

- 单只基金预估必须通过 `FundEstimateTool`；
- 用户问组合今日预估盈亏时，先复用 PortfolioAgent 的持仓结果；缺少持仓结果时再调用 HoldingTool；
- 非交易时段、实时行情不可用、正式净值未更新时，必须明确说明不可估算或数据不足；
- 不允许使用上一交易日行情冒充实时当日预测。

### 7.7 RAGResearchAgent

允许调用：

- VectorSearchTool；
- AnnouncementSearchTool；
- NewsSearchTool。

MVP 规则：

- RAG 无结果时返回 `empty` 或 source_count = 0；
- 公告和新闻必须保留来源 URL 或来源标识；
- 不允许把未检索到的公告内容写进回答。

### 7.8 RiskAgent

允许调用：

- PortfolioRiskTool。

MVP 规则：

- 即使前序工具部分失败，也必须输出基础风险提示；
- 风险规则必须区分“数据不足”和“确定风险”。

### 7.9 ReportAgent

允许调用：

- ReportGenerateTool；
- ComplianceCheckTool。

MVP 规则：

- 只能基于前序 Agent 输出、工具结果和 RAG 来源生成回答；
- 可以使用 `memory_context` 作为用户偏好和上下文参考；
- 如果 `memory.errors` 不为空，必须说明记忆检索不完整；
- 大模型未配置或调用失败时，必须明确回复“大模型调用失败”；
- 不允许回退模板冒充大模型回答；
- 合规检查必须追加免责声明。

### 7.10 EvaluationMonitorAgent

职责：

- 检查最终回答是否包含免责声明；
- 检查是否出现直接买卖建议或确定性收益表述；
- 检查需要 RAG 的问题是否缺少来源；
- 汇总工具、Agent、大模型失败；
- 将监控结果写入 AgentStep，供 `/api/agent/monitor/summary` 汇总。

禁止：

- 替 ReportAgent 重新生成答案；
- 隐藏工具或大模型失败。

### 7.11 MemoryWriteAgent

职责：

- 在本轮报告生成后，从用户问题和识别结果中沉淀长期记忆；
- 当前只沉淀风险偏好、投资周期、关注基金、关注主题；
- 写入 `user_memories` 表；
- 尽量使用当前 LangChain Embeddings 生成向量。

禁止：

- 把模型分析结论当作用户偏好长期保存；
- 在向量化失败时自动切换 embedding provider；
- 静默吞掉向量化失败。

---

## 8. 三个行情/新闻工具的 MVP 口径

### 8.1 SectorTool

当前口径：

```text
东方财富 / 天天基金：主题基金 - 热门主题
https://fund.eastmoney.com/ztjj/#!syl/Y
```

不是：

- 普通行业指数；
- 普通概念板块 BK 行情；
- 纳斯达克等海外指数。

支持能力：

- 热门主题排行榜；
- 单个主题详情；
- 主题阶段收益：实时/当日、近1周、近1月、近3月、近1年、今年来；
- 主题关联基金列表。

示例输入：

```json
{
  "sector_name": "CPO",
  "period": "Y"
}
```

示例输出：

```json
{
  "tool": "SectorTool",
  "status": "success",
  "data": {
    "mode": "hot_theme_detail",
    "matched": {
      "code": "BK000641",
      "name": "CPO",
      "category": "热门主题"
    },
    "selected_period": {
      "key": "Y",
      "label": "近1年",
      "return_pct": 502.71,
      "rank": 3
    },
    "source": "eastmoney_fund_hot_theme"
  }
}
```

### 8.2 StockQuoteTool

当前口径：

- 如果传入股票代码/名称：查询对应个股实时行情；
- 如果传入基金代码：从东方财富基金详情中读取 `stockCodesNew`，再查询基金重仓股实时行情。

示例输入：

```json
{
  "fund_code": "005827"
}
```

示例输出：

```json
{
  "tool": "StockQuoteTool",
  "status": "success",
  "data": {
    "fund_code": "005827",
    "quote_count": 10,
    "source": "eastmoney_fund_stock_codes+eastmoney_quote",
    "quotes": []
  }
}
```

注意：

- 基金重仓股来自公开披露，存在滞后；
- 港股价格必须按对应市场缩放处理；
- 未找到重仓股代码时返回 `failed`，不能编造持仓。

### 8.3 NewsSearchTool

当前口径：

```text
东方财富关键词新闻搜索
https://search-api-web.eastmoney.com/search/jsonp
```

示例输入：

```json
{
  "query": "创新药",
  "limit": 3
}
```

示例输出：

```json
{
  "tool": "NewsSearchTool",
  "status": "success",
  "data": {
    "query": "创新药",
    "news_count": 3,
    "total_hits": 10000,
    "source": "eastmoney_news_search",
    "items": [
      {
        "title": "新闻标题",
        "summary": "新闻摘要",
        "show_time": "2026-06-26 10:40:01",
        "media_name": "界面新闻",
        "url": "http://finance.eastmoney.com/a/xxx.html"
      }
    ]
  }
}
```

### 8.4 DailyFinanceSummaryTool / NewsImpactTool

每日财经摘要和新闻影响分析必须基于真实新闻检索结果：

- `DailyFinanceSummaryTool` 按 A 股、基金、央行、美股、港股、人民币等关键词聚合新闻；
- `NewsImpactTool` 按用户持仓基金名称、基金公司、基金经理等关键词关联新闻；
- 两个工具都支持 `time_range` / `strict_time`；当 `time_range=today` 且 `strict_time=true` 时，只能使用当天新闻；
- 新闻影响方向只做规则初筛：偏利好、偏利空、多空交织、中性、不确定；
- 新闻源失败时返回 `failed` 或在 `failures` 中列出，不得编造新闻摘要；
- 严格日期过滤后无结果时，必须明确说明没有检索到指定日期范围内的相关新闻，不得用旧新闻替代。

示例输出：

```json
{
  "tool": "NewsImpactTool",
  "status": "success",
  "data": {
    "news_count": 6,
    "time_range": "today",
    "strict_time": true,
    "direction_counts": {"positive": 2, "negative": 1, "mixed": 1},
    "risk_flags": ["检索到偏利空新闻，需要关注相关基金短期波动和后续公告。"]
  }
}
```

---

## 9. 失败处理协议

### 9.1 外部数据源失败

如果东方财富、新浪、Ollama、DeepSeek、Postgres、Redis 等服务不可用：

1. 工具必须返回 `failed`；
2. `error` 必须包含真实失败原因；
3. Agent 可以继续执行其他不依赖该工具的任务；
4. ReportAgent 必须说明哪些数据不可用；
5. 不允许擅自新建替代模块或使用假数据。

### 9.2 大模型失败

如果 LLM 未配置、超时、额度不足或 API 返回错误：

```json
{
  "generator": "llm_error",
  "generator_error": "具体错误",
  "answer": "多 Agent 工具链路已完成，但大模型调用失败，系统未生成智能分析回答。"
}
```

禁止：

- 使用模板答案伪装为大模型分析；
- 编造“模型认为”的结论；
- 隐藏失败原因。

### 9.3 RAG 失败或无结果

RAG 检索失败：

- 返回 `failed`；
- 最终回答说明“RAG 检索失败”。

RAG 无命中：

- 返回 `source_count = 0`；
- 最终回答说明“当前资料库未检索到足够来源”。

---

## 10. Trace 协议

每个 Agent 节点执行后必须记录 `AgentStep`。

### 10.1 AgentStep 字段

| 字段 | 说明 |
|---|---|
| trace_id | 所属 Trace |
| step_name | Agent 节点名称 |
| input_data | 当前节点输入 |
| output_data | 当前节点输出 |
| tool_name | 本节点调用工具，多个工具用逗号分隔 |
| latency_ms | 节点耗时 |
| error_message | 错误信息，没有则为空 |

### 10.2 Trace 展示要求

前端智能问答页和 Trace 页至少展示：

- 用户问题；
- Intent 识别结果；
- Planner 任务计划；
- 实际执行 Agent；
- 实际调用工具；
- 每个工具状态；
- RAG 来源；
- 风险提示；
- 大模型状态；
- 最终回答。

---

## 11. 数据来源标记协议

工具返回结果必须尽量带 `source` 字段。

| source | 含义 |
|---|---|
| eastmoney | 东方财富基金数据 |
| eastmoney_fund_hot_theme | 东方财富热门主题 |
| eastmoney_fund_hot_theme_rank | 东方财富热门主题排行榜 |
| eastmoney_fund_stock_codes+eastmoney_quote | 东方财富基金重仓股 + 实时行情 |
| eastmoney_quote | 东方财富实时行情 |
| eastmoney_news_search | 东方财富新闻搜索 |
| eastmoney_fund_announcement | 东方财富基金公告 |
| sina_index_quote | 新浪指数行情 |
| pgvector | PostgreSQL pgvector 检索 |
| llm:deepseek-v4-flash | DeepSeek 大模型生成 |

---

## 12. MVP 验收标准

### 12.1 工具层验收

- `GET /api/agent/tools` 能返回工具目录；
- `FundInfoTool` / `FundNavTool` 本地缺少基金时，必须优先尝试使用现有东方财富真实数据源同步；同步失败时显式返回真实失败原因，不得用演示数据替代。
- `FundEstimateTool` 休市且未取得最新正式净值时必须明确返回不可估算，不得使用上一交易日行情冒充实时预测；若最新正式净值已更新，则返回 `actual_nav_available` 并显示对应净值日期；
- `SectorTool` 使用东方财富热门主题口径；
- `StockQuoteTool` 支持基金代码查询重仓股行情；
- `NewsSearchTool` 支持关键词财经新闻搜索，并支持 `time_range` / `strict_time` 日期过滤；
- `DailyFinanceSummaryTool` 能基于真实新闻检索生成每日财经摘要，默认严格按今日新闻过滤；
- `NewsImpactTool` 能基于用户持仓关联相关新闻并给出规则初筛影响方向，支持今日新闻严格过滤；
- `GET /api/market/estimates/backtest` 只基于已保存估算快照和正式净值计算误差，不得生成历史模拟估算；
- 工具失败时返回 `failed`，不得抛出未处理异常给 ReportAgent；
- 工具空结果时返回 `empty` 或 `success + news_count=0`，不得编造数据。

### 12.1.1 后台任务验收

- 每天 `15:30` 执行 `daily_portfolio_estimate`，为所有组合生成当日预估盈亏；盘后估算只允许使用当日个股行情。
- 每天 `21:00` 执行 `daily_official_nav_update`，同步持仓/自选基金正式净值，并让组合实际收益基于最新净值刷新。
- 每天早上默认 `08:30` 执行 `daily_finance_news_summary`，生成财经新闻摘要并写入通知。
- 每隔 `FUND_SCHEDULE_ANNOUNCEMENT_INTERVAL_MINUTES` 分钟执行 `major_announcement_scan`，为持仓基金重大公告生成提醒。
- 所有后台任务必须写入 `scheduled_job_runs`；失败时记录真实错误，不得静默失败。
- 组合级预估/实际收益快照必须写入 `portfolio_estimate_snapshots`，组合总览可读取当天快照。
- 自动提醒写入 `user_notifications`，按用户、基金、公告编号去重。

### 12.2 Agent 层验收

- FundDataAgent 能调用 FundInfoTool / FundNavTool / SectorTool / StockQuoteTool；
- PortfolioAgent 能调用 HoldingTool / TransactionTool；
- FundEstimateAgent 能调用 FundEstimateTool 并生成单基金/组合预估结果；
- MarketNewsAgent 能调用 DailyFinanceSummaryTool / NewsSearchTool；
- NewsImpactAnalysisAgent 能调用 NewsImpactTool，并在需要时复用 HoldingTool；
- RAGResearchAgent 能调用 VectorSearchTool / AnnouncementSearchTool / NewsSearchTool；
- RiskAgent 能调用 PortfolioRiskTool；
- ReportAgent 能调用 ReportGenerateTool / ComplianceCheckTool；
- EvaluationMonitorAgent 能记录 RAG 来源缺失、工具失败、大模型失败和合规检查问题；
- MemoryAgent 能读取短期会话记忆和长期用户记忆；
- MemoryWriteAgent 能写入 `user_memories`；
- 每次 `/api/agent/chat` 都生成 trace_id；
- Trace 可以查询到完整步骤。

### 12.3 合规验收

- 输出必须包含风险免责声明；
- 不输出买入、卖出、清仓等直接投资建议；
- 不承诺收益；
- 数据不足时明确说明；
- 大模型失败时明确说明失败，不回退模板。

---

## 13. 后续演进方向

MVP 协议稳定后，可升级为更完整的 Tool Runtime：

1. 增加统一 `ToolRequest` / `ToolResponse` Pydantic Schema；
2. 在现有 MCP + 标准 LangChain Tool 基础上增强自动文档；
3. 增加工具级超时、重试和熔断；
4. 增加工具调用缓存；
5. 增加工具权限控制；
6. 增加 Tool Registry 表；
7. 增加工具调用成功率、耗时、失败率统计；
8. 增加更完整的 MCP Streamable HTTP / SSE transport；
9. 后续如需要，可接入外部 MCP Client 或 MCP Server 生态。

---

## 14. 当前 MVP 结论

当前项目工具架构采用“MCP Tool Runtime + LangChain Tool 注册表 + 底层 Python 工具实现 + LangGraph Agent 编排 + Agent Trace”的协议。

该协议的核心不是复杂，而是确定：

- 工具能不能用，一眼可见；
- 调了什么工具，一定可追踪；
- 数据来自哪里，必须可说明；
- 失败了就明确失败；
- 没有实现就标记预留；
- 不允许用模板、假数据或替代模块掩盖真实问题。
