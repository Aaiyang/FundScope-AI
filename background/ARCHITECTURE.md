# Backend Architecture

后端已经按工程项目结构整理到 `background/app`：

```text
app/
├── main.py                 # FastAPI 创建、生命周期、路由挂载
├── config.py               # 环境变量与全局配置
├── database.py             # SQLAlchemy engine/session/Base/runtime schema patcher
├── dependencies.py         # FastAPI 依赖入口
├── models/                 # SQLAlchemy ORM 模型
├── schemas/                # Pydantic 请求/响应模型
├── crud/                   # 轻量数据库读写封装
├── routers/                # API 路由层，保持 /api 路径兼容
├── agents/                 # LangGraph 多 Agent 工作流：graph/memory/state/tracing/nodes
├── tools/                  # MCP Tool Runtime + 标准 LangChain Tool + 底层工具实现
├── rag/                    # RAG：切分、LangChain Embeddings、混合检索、答案生成
├── providers/              # 外部行情/数据源适配
├── llm.py                  # LangChain init_chat_model 大模型客户端
├── report_crawler.py       # 基金财报/公告自动抓取并写入 RAG
├── scheduler.py            # 后台定时任务：估算、净值、新闻摘要、公告提醒
├── services.py             # 组合、持仓、基金报告等业务服务
├── market_service.py       # 行情同步、指标计算、指数对比
├── security.py             # 密码、JWT、当前用户鉴权
├── cache.py                # Redis 缓存封装
└── seed.py                 # MVP 演示数据初始化
```

## Agent 扩展约定

- `app/agents/graph.py` 是唯一真实 LangGraph 编排入口。
- `app/agents/workflow.py` 仅保留旧 import 兼容，不再承载业务流程。
- 新增 Agent 节点放到 `app/agents/nodes/`，签名保持 `node(state: AgentState) -> AgentState`。
- Agent 节点必须通过 `tools/mcp_runtime.py` 的 `build_mcp_runtime(...).invoke(...)` 调用工具，不再直接调用底层工具函数。
- 主图使用 LangGraph `add_conditional_edges`，由 `PlannerAgent` 决定业务 Agent 路径；`RiskAgent`、`ReportAgent`、`EvaluationMonitorAgent`、`MemoryWriteAgent` 是强制收尾节点。
- Agent 调用数据库时优先复用 MCP Tool / LangChain Tool、`crud/` 和 `services.py`，避免在 Agent 节点里散写复杂 SQL。
- Agent 对外接口统一挂在 `routers/agents.py`，不要写回 `main.py`。
- 新工具先在 `tools/agent_tools.py` 写底层实现，再在 `tools/langchain_args.py` 新增 Pydantic Args，最后在 `tools/langchain_registry.py` 用 `langchain.tools.tool(..., args_schema=...)` 注册为标准 LangChain Tool，由 `tools/mcp_runtime.py` 自动暴露为 MCP `tools/list` / `tools/call`。
- 持仓新闻影响使用独立 `NewsImpactAnalysisAgent`，通过 `NewsImpactTool` 支持 `time_range=today` 和 `strict_time=true`；严格日期过滤后无新闻时必须显式说明，不得拿旧新闻替代。
- `FundInfoTool` / `FundNavTool` 本地缺少基金时会先通过现有东方财富 provider 同步真实数据；同步失败才返回失败，不使用演示数据兜底。

## Memory 约定

- 短期记忆：读取同一 `user_id + session_id` 下最近已完成的 `AgentTrace`，注入 `state.memory_context.short_term`。
- 长期记忆：写入 `user_memories` 表，当前支持风险偏好、投资周期、关注基金、关注主题。
- 记忆向量化：使用当前 LangChain Embeddings；失败时只记录错误，不自动切换 provider。
- Checkpoint：LangGraph 使用进程内 checkpointer，`thread_id=user_id:session_id`；跨重启记忆以数据库为准。
- 管理接口：`GET /api/agent/memories`、`DELETE /api/agent/memories/{memory_id}`。

## Agent 监控与图结构

- Trace 列表：`GET /api/agent/traces`。
- Trace 详情：`GET /api/agent/traces/{trace_id}`。
- 监控摘要：`GET /api/agent/monitor/summary`，汇总最近 Trace 的 Agent/Tool 调用次数、失败点、RAG 空来源次数、大模型失败次数和反馈评分。
- 图结构：`GET /api/agent/graph`，返回当前 Agent 节点和边，供前端可视化使用。
- `EvaluationMonitorAgent` 每轮在 `ReportAgent` 后执行，检查免责声明、直接买卖建议、RAG 来源缺失、工具失败和大模型失败。

## RAG/Agent 当前模型组合

- Embedding provider：默认本地 Ollama，`FUND_EMBEDDING_PROVIDER=ollama`；通过 LangChain `OllamaEmbeddings` 调用；也支持 `openai_compatible` 远程 embedding，经 LangChain `OpenAIEmbeddings` 调用。
- Embedding model：`qwen3-embedding:0.6b`。
- Embedding dimension：`1024`，PostgreSQL `document_chunks.embedding_vector` 应为 `vector(1024)`。
- 向量存储策略：JSON embedding 是兜底数据；pgvector 是可选加速/索引列。
- LLM provider：LangChain `init_chat_model`，DeepSeek 作为 OpenAI-compatible endpoint 接入，`FUND_LLM_PROVIDER=deepseek`。
- LLM model：`deepseek-v4-flash`，用于 RAG 答案生成和 Agent 报告生成。
- Prompt：RAG 和 ReportAgent 均使用 LangChain `ChatPromptTemplate`。
- 兜底策略：如果 LLM 未配置或临时不可用，RAG/Agent 必须显式返回“大模型调用失败”，不得退回模板回答或编造分析。
- 密钥规则：`FUND_LLM_API_KEY` 只放在本地 `background/.env`，不要提交。

## 后台定时任务

- 后端启动时会在 FastAPI lifespan 中启动 `background_scheduler`，无需单独启动脚本。
- 可通过 `FUND_SCHEDULER_ENABLED=false` 关闭。
- 默认时间均使用 `Asia/Shanghai`：
  - `FUND_SCHEDULE_ESTIMATE_TIME=15:30`：生成所有组合的基金当日预估盈亏；该任务显式允许盘后收盘价快照估算，但只使用当日个股行情，不使用旧行情替代。
  - `FUND_SCHEDULE_NAV_TIME=21:00`：同步持仓/自选基金正式净值；组合实际收益由最新 `FundNav` 自动计算。
  - `FUND_SCHEDULE_NEWS_TIME=08:30`：生成每日财经新闻摘要，并写入用户通知。
  - `FUND_SCHEDULE_ANNOUNCEMENT_INTERVAL_MINUTES=60`：扫描持仓基金重大公告，命中后写入用户通知并按公告编号去重。
- 运行记录：`GET /api/scheduler/runs`。
- 组合预估快照写入 `portfolio_estimate_snapshots`；组合总览在盘后实时估算不可用时会读取当天保存的快照。
- 调度状态：`GET /api/scheduler/status`。
- 手动触发：`POST /api/scheduler/jobs/{job_name}/run`。
- 用户提醒：`GET /api/notifications`，标记已读用 `POST /api/notifications/{notification_id}/read`。

## 财报/公告自动抓取

- 单基金入口：`POST /api/rag/crawl/fund-reports`。
- 批量入口：`POST /api/rag/crawl/fund-reports/batch`，支持传 `fund_codes` 或 `watchlist_group_id`。
- 文档列表：`GET /api/rag/documents`，支持按 `fund_code` 和 `doc_type` 过滤。
- 当前数据源：东方财富基金公告接口。
- 第一版默认只抓“定期报告/季报/半年报/年报”，可通过 `report_only=false` 抓全部公告。
- 抓取后会自动转换为 RAG 文档，写入 `documents` 和 `document_chunks`。
- 同一基金、同一 `source_url` 会自动跳过，避免重复入库；需要刷新时传 `force_refresh=true`。
- 如果基金基础档案还不存在，抓取模块会先创建一个最小基金档案，后续行情同步再补全。
- 抓取模块和 RAG embedding provider 解耦：数据源可以是远程网页/API，embedding 可以是本地 LangChain OllamaEmbeddings，也可以换成远程 OpenAI-compatible embeddings。

## RAG API

- 文档入库：`POST /api/rag/documents`，自动清洗、切分、生成 embedding。
- 混合检索：`POST /api/rag/search`，pgvector 候选召回 + 查询扩展 + 向量相似度 + 关键词相似度 + MMR 去重重排 + 元数据过滤。
- 问答生成：`POST /api/rag/answer`，返回 `answer`、`sources`、`confidence`、`retrieval`、`quality_metrics`、`citation_metrics`、`generator`。
- 检索评估：`POST /api/rag/evaluate`，返回召回质量、关键词覆盖、来源多样性和需要关注的问题。
- 自动抓取：`POST /api/rag/crawl/fund-reports`，抓取基金财报/公告并入库 RAG。
- 批量抓取：`POST /api/rag/crawl/fund-reports/batch`，面向自选分组/多基金批处理。
- 文档列表：`GET /api/rag/documents`，用于前端展示已入库的 RAG 文档。

## RAG 高级检索能力

- pgvector 优先召回：PostgreSQL + pgvector 可用时，先用 `embedding_vector <=> query_vector` 做数据库侧候选召回；不可用时退回 JSON embedding 内存打分。
- pgvector 索引：启动时尝试创建 HNSW `vector_cosine_ops` 索引；如果 pgvector 版本不支持 HNSW，会尝试 IVFFlat；都失败时不影响基础 RAG。
- 查询扩展：不调用 LLM，使用基金名、基金代码和金融领域词典扩展“季报/风险/持仓/基金经理/规模”等问题，提高召回率。
- MMR 重排：在综合分排序后做最大边际相关性重排，降低同一文档片段扎堆，提高来源多样性。
- 质量指标：返回 best_score、average_score、source_diversity、coverage、candidate_count、scored_count。
- 引用覆盖：RAG answer 返回 `citation_metrics`，检查回答是否使用 `[1]`、`[2]` 等来源引用。
- Agent 监控：`EvaluationMonitorAgent` 会检查 RAG 无来源、弱召回和缺少引用，写入 Trace 与监控摘要。

## pgvector 说明

- 后端启动时会尝试 `CREATE EXTENSION IF NOT EXISTS vector`。
- 如果 `embedding_vector` 不存在，会按 `FUND_EMBEDDING_DIM` 创建。
- 如果模型维度变化，后端会重建 `embedding_vector` 列；这个列只是派生缓存，不会删除原始文档和 JSON embedding。
- 如果 pgvector 不可用，系统仍会使用 JSON embedding 完成 RAG。
