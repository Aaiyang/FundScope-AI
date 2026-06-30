# 基于 LangGraph 的多 Agent 智能基金分析系统需求文档

> 文档版本：v1.0  
> 项目定位：面向求职展示的 AI Agent + RAG + 金融数据分析项目  
> 技术栈：FastAPI、PostgreSQL、pgvector、Redis、Vue、Axios、LangGraph、RAG  
> 免责声明：系统输出仅用于学习、研究和辅助分析，不构成任何投资建议。

---

## 1. 项目背景与目标

### 1.1 项目背景

传统基金管理工具通常侧重于持仓记录、收益统计和净值展示，更多属于 CRUD + 数据看板型系统。为了提升项目在 AI 应用岗位、Agent 工程岗位、LLM 应用开发岗位中的展示价值，本项目将重点从“基金持仓管理工具”升级为“多 Agent 智能基金分析系统”。

系统不仅支持用户录入和管理基金持仓、买入卖出记录，还通过 LangGraph 编排多个专业 Agent，围绕基金查询、组合分析、RAG 检索、市场解读、风险提示、当日涨跌幅预估、报告生成和执行链路追踪等场景进行智能化处理。

### 1.2 项目目标

本项目目标包括：

1. 构建一个完整的基金持仓管理与收益统计系统。
2. 使用 LangGraph 实现多 Agent 工作流编排。
3. 使用 RAG 检索基金公告、定期报告、财经新闻和行业消息。
4. 使用 Tool Calling 让 Agent 能够调用基金数据、行情数据、新闻数据、风险计算和报告生成工具。
5. 建立 Agent State、短期记忆、长期记忆、执行链路追踪和质量评估机制。
6. 实现基金当日涨跌幅预估，帮助用户在正式净值公布前了解组合可能涨跌。
7. 输出结构化基金分析报告、组合诊断报告、每日市场解读和风险提示。
8. 突出 AI Agent 工程化能力，便于后续求职展示。

---

## 2. 项目定位

### 2.1 原始定位

基金持仓管理工具：

- 记录基金持仓；
- 记录买入卖出交易；
- 统计当前市值、收益、收益率；
- 查询基金净值、历史收益、最大回撤、基金经理、持仓结构等信息。

### 2.2 升级后定位

基于 LangGraph 的多 Agent 智能基金分析系统：

- 面向基金投资研究场景；
- 以多 Agent 协作为核心；
- 以 RAG 检索和工具调用为数据基础；
- 以持仓诊断、市场解读、风险提示和报告生成为主要输出；
- 以 Agent 可观测、可评估、可追踪为工程亮点。

### 2.3 项目一句话介绍

本项目是一个基于 FastAPI、PostgreSQL、Redis、Vue、LangGraph 和 RAG 构建的多 Agent 智能基金分析系统，支持基金持仓管理、收益统计、基金数据查询、RAG 公告检索、财经新闻分析、组合风险诊断、当日涨跌幅预估和 AI 研究报告生成。

---

## 3. 目标用户与使用场景

### 3.1 目标用户

| 用户类型 | 需求 |
|---|---|
| 普通基金投资者 | 管理持仓、查看盈亏、理解涨跌原因 |
| 基金研究学习者 | 查询基金数据、阅读公告、生成分析报告 |
| AI 应用开发学习者 | 学习 Agent、RAG、工具调用和工作流编排 |
| 求职者本人 | 展示全栈开发、LLM 应用、Agent 工程化能力 |

### 3.2 核心使用场景

1. 用户录入基金买入、卖出记录，系统自动计算持仓收益。
2. 用户询问“我的基金组合风险高不高”，Agent 自动分析组合。
3. 用户询问“这只基金最近为什么跌”，Agent 结合净值、行业、新闻、公告进行归因。
4. 用户询问“今天我的基金大概亏了多少”，Agent 根据指数、行业和重仓股估算当日涨跌幅。
5. 用户询问“基金经理在季报里怎么看后市”，RAG Agent 检索季报并总结。
6. 用户每天查看“持仓相关新闻摘要”和“组合风险提醒”。
7. 开发者在后台查看 Agent 执行链路、工具调用、RAG 命中片段和输出质量评分。

---

## 4. 总体功能架构

### 4.1 功能模块划分

```text
多 Agent 智能基金分析系统
├── 用户与权限模块
├── 基金持仓管理模块
├── 交易记录管理模块
├── 基金数据查询模块
├── 组合收益统计模块
├── 组合风险分析模块
├── 基金当日涨跌幅预估模块
├── 财经新闻与公告采集模块
├── RAG 文档检索模块
├── 多 Agent 编排模块
├── AI 报告生成模块
├── Agent 执行链路追踪模块
├── Agent 质量评估模块
└── 前端可视化模块
```

### 4.2 Agent 架构概览

```text
用户输入
  ↓
Intent Recognition Agent：意图识别
  ↓
Planner Agent：任务规划
  ↓
Router Agent：选择执行路径
  ├── Fund Data Agent：基金数据查询
  ├── Portfolio Agent：用户持仓分析
  ├── Market News Agent：新闻与行情分析
  ├── RAG Research Agent：公告/季报/新闻检索
  ├── Estimation Agent：当日涨跌幅预估
  └── Risk Agent：风险识别与合规检查
  ↓
Report Agent：整合报告生成
  ↓
Evaluator Agent：输出质量检查
  ↓
返回用户结果 + 记录 Trace
```

---

## 5. 核心业务需求

## 5.1 用户与权限模块

### 5.1.1 用户注册与登录

**功能说明：**  
用户可以注册、登录系统，并管理自己的基金持仓数据。

**功能需求：**

- 支持邮箱或用户名注册。
- 支持账号密码登录。
- 支持 JWT 鉴权。
- 支持用户信息查看与修改。
- 支持区分普通用户和管理员。

**技术实现：**

- FastAPI OAuth2 Password Bearer；
- JWT Token；
- PostgreSQL 存储用户信息；
- Redis 可存储登录状态、验证码或黑名单 Token。

---

## 5.2 基金持仓管理模块

### 5.2.1 持仓录入

**功能说明：**  
用户可以手动录入基金持仓信息。

**字段要求：**

| 字段 | 说明 |
|---|---|
| 基金代码 | 例如 161725 |
| 基金名称 | 可自动补全 |
| 持有份额 | 用户当前持有份额 |
| 持仓成本 | 平均持仓成本 |
| 持仓金额 | 买入总金额 |
| 账户类型 | 场外基金、场内基金、模拟账户等 |
| 备注 | 用户自定义备注 |

**功能需求：**

- 新增持仓。
- 修改持仓。
- 删除持仓。
- 查询持仓列表。
- 自动根据交易记录汇总持仓。
- 支持手动修正持仓成本。

---

### 5.2.2 买入卖出记录管理

**功能说明：**  
记录用户每次基金买入、卖出、分红和转换记录。

**交易类型：**

- 买入；
- 卖出；
- 分红；
- 基金转换；
- 手续费调整；
- 手动修正。

**功能需求：**

- 新增交易记录。
- 修改交易记录。
- 删除交易记录。
- 按基金代码查询交易明细。
- 按时间范围查询交易记录。
- 根据交易记录自动计算持仓份额、成本和已实现收益。

---

## 5.3 组合收益统计模块

### 5.3.1 当前市值统计

**功能说明：**  
系统根据最新净值计算用户当前基金总市值。

**计算指标：**

| 指标 | 说明 |
|---|---|
| 当前市值 | 持有份额 × 最新单位净值 |
| 持仓成本 | 用户买入成本 |
| 浮动盈亏 | 当前市值 - 持仓成本 |
| 累计收益 | 已实现收益 + 浮动盈亏 + 分红 |
| 累计收益率 | 累计收益 / 累计投入 |
| 单只基金仓位 | 单只基金市值 / 组合总市值 |

---

### 5.3.2 收益归因

**功能说明：**  
系统分析组合收益来源，识别哪些基金、行业或主题贡献了主要收益或亏损。

**功能需求：**

- 计算单只基金收益贡献。
- 计算行业板块收益贡献。
- 计算主题基金收益贡献。
- 识别亏损最多的基金。
- 识别收益贡献最高的基金。
- 支持按日、周、月、年维度统计。

---

## 5.4 基金数据查询模块

### 5.4.1 基金基础信息查询

**功能说明：**  
用户可查询单只基金的基础信息。

**数据内容：**

- 基金代码；
- 基金名称；
- 基金类型；
- 基金公司；
- 基金经理；
- 成立日期；
- 最新规模；
- 管理费率；
- 托管费率；
- 申购费率；
- 赎回费率；
- 风险等级。

---

### 5.4.2 净值与历史收益查询

**功能需求：**

- 查询单位净值和累计净值。
- 查询历史净值走势。
- 查询近 1 周、近 1 月、近 3 月、近 6 月、近 1 年、近 3 年收益率。
- 查询年度收益率。
- 支持净值走势图展示。
- 支持与指数或同类基金对比。

---

### 5.4.3 风险指标查询

**指标要求：**

| 指标 | 说明 |
|---|---|
| 最大回撤 | 历史高点到低点的最大跌幅 |
| 波动率 | 基金收益波动程度 |
| 夏普比率 | 单位风险获得的超额收益 |
| 卡玛比率 | 年化收益与最大回撤的比值 |
| 同类排名 | 在同类型基金中的排名 |
| 跟踪误差 | 指数基金与目标指数之间的偏离 |

---

### 5.4.4 持仓结构查询

**功能需求：**

- 查询基金十大重仓股。
- 查询股票、债券、现金等资产配置比例。
- 查询行业分布。
- 查询重仓股变动。
- 查询持仓集中度。
- 查询基金风格是否发生漂移。

---

## 6. Agent 功能需求

## 6.1 Agent 总体设计原则

系统应以 LangGraph 为核心进行 Agent 编排。每个 Agent 应职责单一、输入输出明确、可测试、可追踪、可替换。

### 6.1.1 Agent 应具备的能力

| 能力 | 说明 |
|---|---|
| 意图识别 | 判断用户问题类型 |
| 任务规划 | 将复杂任务拆解为多个子任务 |
| 工具调用 | 调用基金、行情、新闻、RAG、数据库等工具 |
| 多步推理 | 对多个数据源进行综合分析 |
| 状态传递 | 在多个节点之间共享上下文 |
| 记忆管理 | 记住用户关注基金、风险偏好和历史上下文 |
| 风险控制 | 避免生成不合规投资建议 |
| 可观测 | 记录执行链路、工具调用和中间结果 |
| 可评估 | 支持准确率、召回率、幻觉率和用户评分评估 |

### 6.1.2 工具架构 MVP 协议

Agent 工具调用、工具注册、统一返回结构、失败处理、Trace 记录和工具边界以 `docs/tool_architecture_mvp_protocol.md` 为当前 MVP 协议。

MVP 阶段必须遵守：

- 工具失败必须显式返回失败原因；
- 外部真实数据源不可用时，不允许擅自使用假数据或未授权替代模块；
- 大模型调用失败时必须明确告知用户，不允许回退模板冒充大模型回答；
- 预留工具必须标记为 `reserved`，不得作为已实现工具参与分析结论。

---

## 6.2 Intent Recognition Agent：意图识别 Agent

### 6.2.1 功能定位

识别用户自然语言问题的真实意图，提取基金代码、基金名称、时间范围、任务类型和输出要求。

### 6.2.2 支持意图类型

| 意图编码 | 说明 | 示例 |
|---|---|---|
| fund_basic_query | 基金基础查询 | “查一下 161725” |
| fund_performance_analysis | 基金表现分析 | “这只基金最近表现怎么样” |
| portfolio_summary | 持仓汇总 | “我现在基金总共赚了多少” |
| portfolio_risk_analysis | 组合风险分析 | “我的组合风险高不高” |
| news_impact_analysis | 新闻影响分析 | “今天哪些新闻影响我的基金” |
| rag_report_query | 公告/季报问答 | “基金经理在季报里说了什么” |
| fund_estimation | 当日涨跌幅预估 | “今天我大概亏多少钱” |
| fund_compare | 基金对比 | “对比一下白酒基金和消费基金” |
| report_generation | 报告生成 | “生成一份基金分析报告” |
| operation_request | 数据操作 | “帮我新增一笔买入记录” |

### 6.2.3 输出格式

```json
{
  "intent": "portfolio_risk_analysis",
  "fund_codes": ["161725"],
  "fund_names": ["招商中证白酒指数"],
  "time_range": "recent_3_months",
  "need_rag": true,
  "need_market_data": true,
  "need_user_portfolio": true,
  "confidence": 0.92
}
```

---

## 6.3 Planner Agent：任务规划 Agent

### 6.3.1 功能定位

根据用户意图生成可执行任务计划，并决定需要调用哪些 Agent 和工具。

### 6.3.2 规划示例

用户输入：

```text
帮我分析一下我的新能源基金最近为什么跌。
```

Planner Agent 输出：

```json
{
  "task_plan": [
    {"step": 1, "agent": "PortfolioAgent", "action": "query_user_holdings"},
    {"step": 2, "agent": "FundDataAgent", "action": "filter_new_energy_funds"},
    {"step": 3, "agent": "FundDataAgent", "action": "query_recent_nav_performance"},
    {"step": 4, "agent": "NewsImpactAnalysisAgent", "action": "query_holding_related_news"},
    {"step": 5, "agent": "RAGResearchAgent", "action": "retrieve_fund_reports"},
    {"step": 6, "agent": "RiskAgent", "action": "generate_risk_flags"},
    {"step": 7, "agent": "ReportAgent", "action": "generate_final_report"}
  ]
}
```

---

## 6.4 Router Agent：路由 Agent

### 6.4.1 功能定位

根据 Intent Agent 和 Planner Agent 的输出，决定 LangGraph 工作流下一步执行路径。

### 6.4.2 路由规则

| 条件 | 路由目标 |
|---|---|
| 只需要基金基础数据 | FundDataAgent |
| 需要分析用户持仓 | PortfolioAgent |
| 需要公告或季报依据 | RAGResearchAgent |
| 需要新闻影响分析 | NewsImpactAnalysisAgent |
| 需要今日涨跌估算 | EstimationAgent |
| 需要风险提示 | RiskAgent |
| 需要输出完整报告 | ReportAgent |

---

## 6.5 Fund Data Agent：基金数据 Agent

### 6.5.1 功能定位

负责查询、清洗和标准化基金相关结构化数据。

### 6.5.2 功能需求

- 查询基金基础信息。
- 查询基金历史净值。
- 查询基金阶段收益。
- 查询风险指标。
- 查询基金经理信息。
- 查询基金规模变化。
- 查询基金行业配置。
- 查询十大重仓股。
- 查询同类基金对比数据。

### 6.5.3 可调用工具

| 工具 | 说明 |
|---|---|
| FundInfoTool | 查询基金基础信息 |
| FundNavTool | 查询基金净值 |
| FundReturnTool | 查询历史收益 |
| FundHoldingTool | 查询基金持仓结构 |
| FundManagerTool | 查询基金经理信息 |
| FundCompareTool | 查询同类基金对比 |

---

## 6.6 Portfolio Agent：持仓分析 Agent

### 6.6.1 功能定位

负责分析用户当前基金组合，包括持仓、市值、盈亏、仓位、行业暴露、重仓股重合度和组合风险。

### 6.6.2 功能需求

- 查询用户持仓列表。
- 查询用户交易记录。
- 计算组合当前市值。
- 计算累计收益和收益率。
- 计算单只基金仓位占比。
- 计算行业板块暴露比例。
- 识别重复持仓和隐形集中度。
- 分析组合收益贡献。
- 分析组合风险等级。

### 6.6.3 输出示例

```json
{
  "total_market_value": 100000,
  "total_profit": 8500,
  "total_return_rate": 0.085,
  "top_position_fund": "招商中证白酒指数",
  "top_position_ratio": 0.35,
  "sector_exposure": {
    "白酒": 0.35,
    "新能源": 0.28,
    "医药": 0.18
  },
  "risk_flags": ["行业集中度较高", "白酒板块暴露较高"]
}
```

---

## 6.7 Market News Agent：市场新闻分析 Agent

### 6.7.1 功能定位

负责抓取、筛选、摘要和分析财经新闻、行业消息、政策变化。持仓相关新闻影响分析拆分给 `NewsImpactAnalysisAgent`，避免市场摘要和个人持仓影响混在同一个节点里。

### 6.7.2 功能需求

- 自动采集财经新闻。
- 自动采集行业板块消息。
- 自动采集基金公告。
- 为 `NewsImpactAnalysisAgent` 提供可复用的新闻搜索能力。
- 对新闻进行摘要。
- 生成每日财经消息摘要。

## 6.7.4 News Impact Analysis Agent：新闻影响分析 Agent

### 功能定位

负责根据当前用户持仓基金，检索指定日期范围内的相关新闻，并对潜在影响方向做规则初筛。

### 功能需求

- 根据用户持仓基金匹配相关新闻；
- 根据基金名称、基金公司、基金经理、基金代码等关键词检索；
- 支持 `time_range=today` 和 `strict_time=true`，严格只使用当天新闻；
- 判断新闻影响方向：偏利好、偏利空、多空交织、中性、不确定；
- 严格日期过滤后没有新闻时，必须明确说明未检索到，不得使用旧新闻替代。

### 6.7.3 新闻分类

| 分类 | 示例 |
|---|---|
| 宏观政策 | 利率、货币政策、财政政策 |
| 行业事件 | 新能源、白酒、医药、半导体行业消息 |
| 公司事件 | 重仓股财报、并购、监管事件 |
| 市场情绪 | 大盘大涨大跌、北向资金、成交量变化 |
| 基金公告 | 分红、限购、基金经理变更、季报披露 |

---

## 6.8 RAG Research Agent：RAG 研究 Agent

### 6.8.1 功能定位

负责从基金公告、招募说明书、季报、半年报、年报、财经新闻和行业材料中检索相关内容，并生成带来源依据的分析结论。

### 6.8.2 文档来源

- 基金招募说明书；
- 基金定期报告；
- 基金季度报告；
- 基金临时公告；
- 基金经理访谈；
- 财经新闻；
- 行业研报摘要；
- 指数编制说明；
- 板块行情解读。

### 6.8.3 RAG 流程

```text
文档采集
  ↓
文本清洗
  ↓
文档切分
  ↓
Embedding 向量化
  ↓
存入 pgvector
  ↓
用户问题向量化
  ↓
相似度召回
  ↓
重排序
  ↓
上下文压缩
  ↓
生成带来源的回答
```

### 6.8.4 检索结果要求

RAG Agent 返回结果应包含：

- 文档标题；
- 文档类型；
- 发布日期；
- 来源链接或来源标识；
- 命中文本片段；
- 相似度分数；
- 引用编号。

---

## 6.9 Estimation Agent：基金当日涨跌幅预估 Agent

### 6.9.1 功能定位

在基金正式净值公布前，基于基金重仓股、行业板块、指数行情和历史估算误差，预估基金当日涨跌幅及用户组合预估盈亏。

### 6.9.2 输入数据

- 用户持仓基金；
- 基金最新十大重仓股；
- 重仓股当日涨跌幅；
- 相关指数当日涨跌幅；
- 行业板块涨跌幅；
- 基金历史净值涨跌幅；
- 历史估算误差；
- 基金仓位比例。

### 6.9.3 估算逻辑

基础估算公式：

```text
基金预估涨跌幅 = Σ(重仓股权重 × 个股涨跌幅) + 行业因子修正 + 指数因子修正 + 历史误差修正
```

组合预估盈亏：

```text
用户今日预估盈亏 = Σ(单只基金当前市值 × 单只基金预估涨跌幅)
```

### 6.9.4 输出内容

- 单只基金预估涨跌幅；
- 单只基金预估盈亏；
- 组合预估涨跌幅；
- 组合预估盈亏金额；
- 主要影响行业；
- 主要影响重仓股；
- 置信度；
- 历史平均误差；
- 风险提示。

### 6.9.5 风险提示

系统必须提示：

- 基金实际净值由基金公司公布为准；
- 估算结果可能与正式净值存在偏差；
- 基金持仓存在滞后披露问题；
- 重仓股仅代表历史披露数据，不能完全代表当前持仓；
- 估算结果不构成投资建议。

---

## 6.10 Risk Agent：风险识别与合规 Agent

### 6.10.1 功能定位

负责识别基金风险、组合风险、AI 输出合规风险，并生成风险提示。

### 6.10.2 风险识别范围

| 风险类型 | 说明 |
|---|---|
| 单只基金仓位过高 | 单只基金占组合比例过大 |
| 行业集中度过高 | 多只基金集中在同一行业 |
| 重仓股重合度过高 | 多只基金持有相同核心股票 |
| 最大回撤较大 | 基金历史回撤超出用户风险承受能力 |
| 波动率较高 | 基金短期波动明显 |
| 基金经理变更 | 可能影响基金风格和业绩连续性 |
| 规模异常变化 | 规模过小或短期大幅申赎 |
| 风格漂移 | 实际持仓偏离基金名称或投资目标 |
| 新闻事件风险 | 政策、行业、公司事件引发波动 |
| AI 合规风险 | 输出中出现直接投资建议或绝对化表述 |

### 6.10.3 合规审查规则

禁止输出：

- “建议你买入”；
- “建议你清仓”；
- “这只基金一定会上涨”；
- “稳赚”；
- “保证收益”；
- “现在是最佳买点”；
- 未标注来源的确定性结论。

应改写为：

- “可以关注该基金的波动风险”；
- “从历史数据看，该基金回撤较大”；
- “该结论仅基于当前可获得信息”；
- “不构成投资建议”。

---

## 6.11 Report Agent：报告生成 Agent

### 6.11.1 功能定位

整合多个 Agent 的结果，生成结构化、可读性强、可追溯的基金分析报告。

### 6.11.2 报告类型

| 报告类型 | 说明 |
|---|---|
| 单只基金分析报告 | 分析某只基金的表现、风险、持仓和新闻 |
| 用户组合诊断报告 | 分析用户整体持仓、收益和风险 |
| 今日预估盈亏报告 | 估算组合当日涨跌和盈亏 |
| 财经新闻摘要报告 | 总结当日财经消息和持仓影响 |
| 基金对比报告 | 对比多只基金的收益、风险和持仓 |
| RAG 季报解读报告 | 基于基金季报生成分析摘要 |

### 6.11.3 单只基金分析报告结构

1. 基金基础信息；
2. 净值走势与阶段收益；
3. 最大回撤与风险指标；
4. 持仓结构与行业分布；
5. 基金经理分析；
6. 同类基金对比；
7. 近期公告与新闻摘要；
8. AI 综合分析；
9. 风险提示；
10. 数据来源与免责声明。

### 6.11.4 用户组合诊断报告结构

1. 组合总览；
2. 当前市值与累计收益；
3. 单只基金仓位分布；
4. 行业板块暴露；
5. 重仓股重合度；
6. 收益贡献分析；
7. 风险识别；
8. 持仓相关新闻影响；
9. 后续关注点；
10. 免责声明。

---

## 6.12 Evaluator Agent：评估 Agent

### 6.12.1 功能定位

负责对 Agent 输出进行质量评估，用于调试、优化和求职展示。

### 6.12.2 评估维度

| 指标 | 说明 |
|---|---|
| Intent Accuracy | 意图识别是否准确 |
| Tool Success Rate | 工具调用是否成功 |
| Retrieval Hit Rate | RAG 是否召回有效内容 |
| Citation Coverage | 是否有足够来源支撑 |
| Hallucination Risk | 是否存在无依据结论 |
| Risk Warning Coverage | 是否包含必要风险提示 |
| Compliance Pass Rate | 是否通过合规审查 |
| Latency | 响应耗时 |
| User Rating | 用户评分 |

### 6.12.3 输出示例

```json
{
  "trace_id": "trace_202406250001",
  "intent_correct": true,
  "tools_success": true,
  "rag_hit_count": 5,
  "citation_coverage": 0.86,
  "risk_warning_included": true,
  "compliance_passed": true,
  "latency_ms": 4200,
  "score": 8.7
}
```

---

## 7. LangGraph 工作流设计

## 7.1 通用问答工作流

```text
START
  ↓
parse_user_input
  ↓
recognize_intent
  ↓
plan_task
  ↓
route_task
  ↓
execute_tools
  ↓
retrieve_context_if_needed
  ↓
analyze_result
  ↓
compliance_check
  ↓
generate_answer
  ↓
evaluate_answer
  ↓
save_trace
  ↓
END
```

## 7.2 持仓风险分析工作流

```text
用户问题
  ↓
Intent Agent：识别为 portfolio_risk_analysis
  ↓
Portfolio Agent：读取用户持仓
  ↓
Fund Data Agent：查询基金行业配置和重仓股
  ↓
Risk Agent：计算集中度、回撤、波动率
  ↓
RAG Agent：检索公告和风险描述
  ↓
Report Agent：生成组合风险报告
  ↓
Evaluator Agent：检查来源和合规性
  ↓
返回结果
```

## 7.3 今日涨跌幅预估工作流

```text
用户问题
  ↓
Intent Agent：识别为 fund_estimation
  ↓
Portfolio Agent：获取用户持仓
  ↓
Fund Data Agent：获取基金重仓股和行业配置
  ↓
Market Tool：获取指数、行业、个股涨跌幅
  ↓
Estimation Agent：计算预估涨跌幅
  ↓
Risk Agent：生成误差和风险提示
  ↓
Report Agent：生成今日预估盈亏报告
  ↓
保存预估结果用于后续回测
```

## 7.4 RAG 季报解读工作流

```text
用户问题
  ↓
Intent Agent：识别为 rag_report_query
  ↓
Fund Data Agent：识别基金代码和报告期
  ↓
RAG Agent：检索相关季报片段
  ↓
Rerank：重排序召回内容
  ↓
Context Compressor：压缩上下文
  ↓
Report Agent：生成季报解读
  ↓
Risk Agent：检查结论是否过度推断
  ↓
返回带来源的回答
```

---

## 8. Tool Calling 工具设计

### 8.1 工具列表

| 工具名称 | 功能 | 数据来源 |
|---|---|---|
| FundInfoTool | 查询基金基础信息 | 基金数据库 / 外部接口 |
| FundNavTool | 查询净值数据 | 基金数据库 / 外部接口 |
| FundReturnTool | 查询阶段收益 | 计算服务 |
| FundHoldingTool | 查询基金持仓结构 | 基金报告 / 外部接口 |
| HoldingTool | 查询用户持仓 | PostgreSQL |
| TransactionTool | 查询交易记录 | PostgreSQL |
| PortfolioStatsTool | 计算组合收益 | 计算服务 |
| PortfolioRiskTool | 计算组合风险 | 计算服务 |
| StockQuoteTool | 查询股票行情 | 外部行情接口 |
| IndexQuoteTool | 查询指数行情 | 外部行情接口 |
| SectorQuoteTool | 查询行业板块行情 | 外部行情接口 |
| NewsSearchTool | 查询财经新闻 | 新闻源 / 搜索接口 |
| AnnouncementTool | 查询基金公告 | 基金公告库 |
| VectorSearchTool | RAG 向量检索 | pgvector |
| FundEstimateTool | 估算基金涨跌幅 | 计算服务 |
| ReportGenerateTool | 生成报告 | LLM |
| ComplianceCheckTool | 合规检查 | 规则 + LLM |
| TraceLogTool | 记录执行链路 | PostgreSQL / Redis |

### 8.2 工具调用规范

每个 Tool 应具备统一输入输出格式：

```python
class ToolResult(BaseModel):
    success: bool
    data: dict | list | None
    error_code: str | None = None
    error_message: str | None = None
    source: str | None = None
    latency_ms: int | None = None
```

### 8.3 工具失败处理

工具失败时应支持：

- 自动重试；
- 降级到缓存数据；
- 返回部分结果；
- 记录失败原因；
- 告知用户数据可能不完整。

---

## 9. Agent State 设计

### 9.1 State 字段设计

```python
from typing import TypedDict, List, Dict, Any

class AgentState(TypedDict, total=False):
    user_id: str
    session_id: str
    trace_id: str
    user_query: str
    intent: str
    intent_confidence: float
    fund_codes: List[str]
    fund_names: List[str]
    portfolio_id: str
    time_range: str
    task_plan: List[Dict[str, Any]]
    current_step: str
    tool_results: Dict[str, Any]
    retrieved_docs: List[Dict[str, Any]]
    market_data: Dict[str, Any]
    portfolio_data: Dict[str, Any]
    estimation_result: Dict[str, Any]
    risk_flags: List[str]
    compliance_result: Dict[str, Any]
    final_answer: str
    sources: List[Dict[str, Any]]
    errors: List[Dict[str, Any]]
```

### 9.2 State 管理要求

- 每次对话生成唯一 trace_id。
- 每个节点只更新自己负责的 State 字段。
- State 可持久化，用于追踪和回放。
- 敏感字段不传给大模型。
- 重要中间结果写入 trace 日志。

---

## 10. RAG 系统设计

## 10.1 文档入库流程

```text
文档采集
  ↓
格式解析：PDF / HTML / TXT / Markdown
  ↓
文本清洗：去页眉、页脚、广告、免责声明重复段
  ↓
元数据提取：基金代码、基金名称、报告期、发布日期、文档类型
  ↓
文本切分：按标题、段落、token 长度切分
  ↓
Embedding 向量化
  ↓
写入 PostgreSQL + pgvector
  ↓
建立索引
```

## 10.2 文档元数据

| 字段 | 说明 |
|---|---|
| doc_id | 文档 ID |
| fund_code | 基金代码 |
| fund_name | 基金名称 |
| doc_type | 季报、年报、公告、新闻等 |
| title | 文档标题 |
| publish_date | 发布日期 |
| source_url | 来源链接 |
| chunk_index | 分片序号 |
| content | 分片文本 |
| embedding | 向量 |

## 10.3 检索策略

- 向量相似度检索；
- 关键词过滤；
- 基金代码过滤；
- 时间范围过滤；
- 文档类型过滤；
- Rerank 重排序；
- 多路召回；
- 上下文压缩。

## 10.4 RAG 回答要求

- 回答必须基于召回内容。
- 关键结论需要标明来源。
- 当检索结果不足时，应明确说明“当前资料不足”。
- 不允许根据不存在的公告或新闻编造结论。

---

## 11. 数据库设计

## 11.1 主要数据表

### users 用户表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 用户 ID |
| username | varchar | 用户名 |
| email | varchar | 邮箱 |
| password_hash | varchar | 密码哈希 |
| risk_preference | varchar | 风险偏好 |
| created_at | timestamp | 创建时间 |
| updated_at | timestamp | 更新时间 |

### funds 基金基础信息表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 主键 |
| fund_code | varchar | 基金代码 |
| fund_name | varchar | 基金名称 |
| fund_type | varchar | 基金类型 |
| fund_company | varchar | 基金公司 |
| manager_name | varchar | 基金经理 |
| establish_date | date | 成立日期 |
| risk_level | varchar | 风险等级 |
| management_fee | numeric | 管理费率 |
| custodian_fee | numeric | 托管费率 |
| created_at | timestamp | 创建时间 |

### fund_navs 基金净值表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 主键 |
| fund_code | varchar | 基金代码 |
| nav_date | date | 净值日期 |
| unit_nav | numeric | 单位净值 |
| accumulated_nav | numeric | 累计净值 |
| daily_return | numeric | 日涨跌幅 |

### portfolios 投资组合表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 组合 ID |
| user_id | UUID | 用户 ID |
| name | varchar | 组合名称 |
| description | text | 描述 |
| created_at | timestamp | 创建时间 |

### holdings 持仓表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 主键 |
| user_id | UUID | 用户 ID |
| portfolio_id | UUID | 组合 ID |
| fund_code | varchar | 基金代码 |
| shares | numeric | 持有份额 |
| cost_amount | numeric | 持仓成本 |
| average_cost | numeric | 平均成本 |
| created_at | timestamp | 创建时间 |
| updated_at | timestamp | 更新时间 |

### transactions 交易记录表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 主键 |
| user_id | UUID | 用户 ID |
| portfolio_id | UUID | 组合 ID |
| fund_code | varchar | 基金代码 |
| transaction_type | varchar | buy/sell/dividend/transfer |
| transaction_date | date | 交易日期 |
| amount | numeric | 金额 |
| shares | numeric | 份额 |
| nav | numeric | 成交净值 |
| fee | numeric | 手续费 |
| created_at | timestamp | 创建时间 |

### documents RAG 文档表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 文档 ID |
| fund_code | varchar | 基金代码 |
| title | varchar | 文档标题 |
| doc_type | varchar | 文档类型 |
| publish_date | date | 发布日期 |
| source_url | text | 来源 |
| created_at | timestamp | 入库时间 |

### document_chunks RAG 分片表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 分片 ID |
| doc_id | UUID | 文档 ID |
| chunk_index | int | 分片序号 |
| content | text | 文本内容 |
| embedding | vector | 向量 |
| metadata | jsonb | 元数据 |

### agent_traces Agent 执行链路表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | Trace ID |
| user_id | UUID | 用户 ID |
| session_id | varchar | 会话 ID |
| user_query | text | 用户输入 |
| intent | varchar | 识别意图 |
| final_answer | text | 最终回答 |
| status | varchar | success/failed |
| latency_ms | int | 总耗时 |
| created_at | timestamp | 创建时间 |

### agent_steps Agent 步骤表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 步骤 ID |
| trace_id | UUID | Trace ID |
| step_name | varchar | 节点名称 |
| input_data | jsonb | 输入 |
| output_data | jsonb | 输出 |
| tool_name | varchar | 工具名称 |
| latency_ms | int | 耗时 |
| error_message | text | 错误信息 |
| created_at | timestamp | 创建时间 |

### agent_feedback 用户反馈表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 反馈 ID |
| trace_id | UUID | Trace ID |
| user_id | UUID | 用户 ID |
| rating | int | 评分 |
| feedback_type | varchar | useful/not_useful/error |
| comment | text | 用户评论 |
| created_at | timestamp | 创建时间 |

### fund_estimations 涨跌幅预估表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 主键 |
| fund_code | varchar | 基金代码 |
| estimate_date | date | 估算日期 |
| estimated_return | numeric | 预估涨跌幅 |
| actual_return | numeric | 实际涨跌幅 |
| error_rate | numeric | 误差 |
| confidence | numeric | 置信度 |
| factors | jsonb | 影响因子 |
| created_at | timestamp | 创建时间 |

---

## 12. Redis 缓存设计

## 12.1 缓存内容

| Key 示例 | 内容 | 过期时间 |
|---|---|---|
| fund:info:{fund_code} | 基金基础信息 | 24 小时 |
| fund:nav:{fund_code}:latest | 最新净值 | 6 小时 |
| market:index:{index_code}:today | 指数行情 | 5 分钟 |
| market:sector:{sector_code}:today | 行业行情 | 5 分钟 |
| user:portfolio:{user_id} | 用户持仓快照 | 10 分钟 |
| rag:query:{hash} | RAG 检索结果缓存 | 1 小时 |
| agent:state:{trace_id} | Agent 临时状态 | 2 小时 |
| task:status:{task_id} | 异步任务状态 | 24 小时 |

## 12.2 缓存策略

- 高频基金基础数据使用 Redis 缓存；
- 行情数据短时间缓存；
- 用户持仓变更后主动失效；
- RAG 检索结果按 query hash 缓存；
- Agent 中间状态可短期缓存，用于失败恢复。

---

## 13. 后端接口设计

## 13.1 用户接口

### 注册

```http
POST /api/auth/register
```

### 登录

```http
POST /api/auth/login
```

### 获取当前用户

```http
GET /api/users/me
```

---

## 13.2 基金接口

### 查询基金基础信息

```http
GET /api/funds/{fund_code}
```

### 查询基金历史净值

```http
GET /api/funds/{fund_code}/navs?start_date=2024-01-01&end_date=2024-12-31
```

### 查询基金持仓结构

```http
GET /api/funds/{fund_code}/holdings
```

### 查询基金同类对比

```http
GET /api/funds/{fund_code}/compare
```

---

## 13.3 持仓接口

### 查询持仓列表

```http
GET /api/portfolios/{portfolio_id}/holdings
```

### 新增持仓

```http
POST /api/portfolios/{portfolio_id}/holdings
```

### 修改持仓

```http
PUT /api/holdings/{holding_id}
```

### 删除持仓

```http
DELETE /api/holdings/{holding_id}
```

---

## 13.4 交易记录接口

### 查询交易记录

```http
GET /api/transactions?portfolio_id=xxx&fund_code=161725
```

### 新增交易记录

```http
POST /api/transactions
```

### 修改交易记录

```http
PUT /api/transactions/{transaction_id}
```

### 删除交易记录

```http
DELETE /api/transactions/{transaction_id}
```

---

## 13.5 Agent 智能问答接口

```http
POST /api/agent/chat
```

请求参数：

```json
{
  "user_id": "string",
  "session_id": "string",
  "message": "帮我分析一下我的基金组合风险",
  "context": {}
}
```

响应参数：

```json
{
  "answer": "string",
  "intent": "portfolio_risk_analysis",
  "used_agents": ["PortfolioAgent", "RiskAgent", "ReportAgent"],
  "used_tools": ["HoldingTool", "PortfolioRiskTool"],
  "risk_flags": ["行业集中度较高"],
  "sources": [],
  "trace_id": "string"
}
```

---

## 13.6 Agent Trace 查询接口

```http
GET /api/agent/traces/{trace_id}
```

响应参数：

```json
{
  "trace_id": "string",
  "user_query": "string",
  "intent": "portfolio_risk_analysis",
  "steps": [
    {
      "node": "IntentRecognitionAgent",
      "input": {},
      "output": {},
      "latency_ms": 120
    }
  ],
  "final_answer": "string"
}
```

---

## 13.7 Agent 反馈接口

```http
POST /api/agent/feedback
```

请求参数：

```json
{
  "trace_id": "string",
  "rating": 4,
  "feedback_type": "useful",
  "comment": "分析清楚，但希望更多数据来源"
}
```

---

## 13.8 RAG 检索接口

```http
POST /api/rag/search
```

请求参数：

```json
{
  "query": "基金经理怎么看后市",
  "fund_code": "161725",
  "doc_types": ["quarterly_report", "announcement"],
  "top_k": 5
}
```

---

## 13.9 涨跌幅预估接口

```http
POST /api/estimate/portfolio-today
```

请求参数：

```json
{
  "user_id": "string",
  "portfolio_id": "string"
}
```

响应参数：

```json
{
  "estimate_date": "2026-06-25",
  "portfolio_estimated_return": -0.012,
  "portfolio_estimated_profit": -1200.50,
  "funds": [
    {
      "fund_code": "161725",
      "estimated_return": -0.018,
      "estimated_profit": -350.20,
      "confidence": 0.72,
      "main_factors": ["白酒板块下跌", "重仓股回调"]
    }
  ],
  "disclaimer": "预估结果仅供参考，不构成投资建议。"
}
```

---

## 14. 前端页面设计

## 14.1 页面列表

| 页面 | 功能 |
|---|---|
| 登录注册页 | 用户登录注册 |
| 首页 Dashboard | 展示组合市值、收益、风险、今日估算 |
| 持仓管理页 | 查看、新增、修改、删除持仓 |
| 交易记录页 | 管理买入卖出记录 |
| 基金详情页 | 展示基金净值、收益、风险、持仓、公告 |
| 智能问答页 | 与多 Agent 对话 |
| 基金分析报告页 | 展示 AI 生成报告 |
| 今日预估盈亏页 | 展示正式净值前的估算收益 |
| 持仓相关新闻页 | 展示与用户持仓关联的新闻 |
| Agent Trace 页面 | 展示 Agent 执行链路 |
| RAG 文档管理页 | 上传、解析和检索文档 |
| Agent 评估 Dashboard | 展示意图识别、工具调用、RAG 命中和用户评分 |

---

## 14.2 首页 Dashboard

### 展示内容

- 组合总市值；
- 累计收益；
- 累计收益率；
- 今日预估盈亏；
- 单只基金仓位占比；
- 行业板块暴露；
- 风险提醒；
- 持仓相关新闻；
- AI 每日摘要。

---

## 14.3 智能问答页

### 功能需求

- 支持自然语言输入；
- 支持展示 Agent 思考步骤摘要；
- 支持展示调用了哪些工具；
- 支持展示引用来源；
- 支持展示风险提示；
- 支持用户反馈评分；
- 支持历史会话记录。

### 示例问题推荐

- “帮我分析一下我的基金组合。”
- “今天我的基金大概涨跌多少？”
- “这只基金最近为什么跌？”
- “基金经理在季报里怎么看后市？”
- “我的组合是不是太集中在新能源了？”

---

## 14.4 Agent Trace 页面

### 页面目标

这是求职展示中的重点页面，用于体现 Agent 工程化能力。

### 展示内容

- Trace ID；
- 用户输入；
- 识别意图；
- 任务规划；
- LangGraph 节点执行顺序；
- 每个节点输入输出；
- 调用工具列表；
- RAG 召回片段；
- Token 消耗；
- 节点耗时；
- 错误信息；
- 最终输出；
- 用户评分。

---

## 15. 技术架构设计

## 15.1 总体技术栈

| 层级 | 技术 |
|---|---|
| 前端 | Vue 3、Vite、Axios、Pinia、Element Plus / Ant Design Vue、ECharts |
| 后端 | FastAPI、Pydantic、SQLAlchemy、Alembic |
| 数据库 | PostgreSQL、pgvector |
| 缓存 | Redis |
| Agent 编排 | LangGraph |
| RAG | Embedding Model、pgvector、Rerank、文本切分 |
| 异步任务 | Celery / RQ / APScheduler |
| 文件处理 | PDF Parser、HTML Parser、Markdown Parser |
| 部署 | Docker、Docker Compose、Nginx |
| 监控 | 日志、Trace、Agent Dashboard |

---

## 15.2 后端分层架构

```text
app
├── api              # 路由层
├── core             # 配置、安全、鉴权
├── models           # SQLAlchemy 模型
├── schemas          # Pydantic DTO
├── services         # 业务服务
├── agents           # LangGraph Agent 节点
├── tools            # Agent 可调用工具
├── rag              # RAG 文档处理与检索
├── tasks            # 定时任务和异步任务
├── repositories     # 数据访问层
├── utils            # 工具函数
└── tests            # 测试
```

---

## 15.3 前端分层架构

```text
src
├── api              # Axios 请求封装
├── assets           # 静态资源
├── components       # 通用组件
├── views            # 页面
├── router           # 路由
├── store            # Pinia 状态管理
├── utils            # 工具函数
├── charts           # ECharts 图表封装
└── types            # TypeScript 类型定义
```

---

## 16. 异步任务设计

## 16.1 定时任务

| 任务 | 执行时间 | 说明 |
|---|---|---|
| 基金净值更新 | 每日晚上 | 拉取正式净值 |
| 行情数据更新 | 交易时间内 | 更新指数、行业、股票行情 |
| 新闻采集 | 每小时 / 每日 | 抓取财经新闻 |
| 公告采集 | 每日 | 抓取基金公告 |
| RAG 文档入库 | 新文档后触发 | 切分并向量化 |
| 持仓日报生成 | 每日收盘后 | 生成用户日报 |
| 预估误差回测 | 正式净值更新后 | 对比估算与实际结果 |

## 16.2 异步任务状态

任务状态包括：

- pending；
- running；
- success；
- failed；
- retrying；
- cancelled。

---

## 17. 安全与合规需求

## 17.1 数据安全

- 用户持仓数据仅用户本人可见。
- 密码必须加密存储。
- JWT 设置过期时间。
- 敏感接口需要鉴权。
- 删除数据需要二次确认。
- Agent 日志中避免保存用户敏感信息明文。

## 17.2 金融合规提示

系统必须在以下场景展示免责声明：

- 基金分析报告；
- 组合风险报告；
- 当日涨跌幅预估；
- 新闻影响分析；
- AI 智能问答；
- 基金对比结果。

免责声明文本：

```text
本系统生成的内容基于公开数据、用户录入数据和模型分析结果，仅供学习研究和辅助参考，不构成任何投资建议、买卖建议或收益承诺。基金有风险，投资需谨慎，实际基金净值以基金公司正式披露为准。
```

---

## 18. 非功能需求

## 18.1 性能需求

| 场景 | 要求 |
|---|---|
| 普通基金查询 | 1 秒内返回缓存结果 |
| 持仓统计 | 2 秒内返回 |
| RAG 检索 | 5 秒内返回 |
| Agent 智能问答 | 10 秒内返回主要结果 |
| 报告生成 | 支持异步任务 |
| 大批量文档入库 | 异步执行 |

## 18.2 可用性需求

- 工具调用失败时返回部分结果；
- 外部数据源异常时使用缓存；
- RAG 无结果时明确说明资料不足；
- Agent 超时时支持任务重试；
- 前端展示加载状态和错误提示。

## 18.3 可扩展性需求

- Agent 节点可独立扩展；
- Tool 可插拔；
- 支持替换 LLM 模型；
- 支持替换 Embedding 模型；
- 支持新增股票、债券、ETF 等资产类型；
- 支持新增更多评估指标。

---

## 19. 项目迭代计划

## 19.1 MVP 版本：基础系统 + 单 Agent

目标：完成可用的基金管理和基础 AI 问答。

功能范围：

- 用户登录注册；
- 基金持仓管理；
- 交易记录管理；
- 基金基础信息查询；
- 净值与收益统计；
- 简单智能问答；
- 基础 RAG 检索；
- 单只基金分析报告。

---

## 19.2 V1 版本：多 Agent 工作流

目标：突出 LangGraph 和多 Agent 协作。

功能范围：

- Intent Agent；
- Planner Agent；
- Fund Data Agent；
- Portfolio Agent；
- RAG Research Agent；
- Risk Agent；
- Report Agent；
- Agent Trace 记录；
- 智能问答页展示调用工具和来源。

---

## 19.3 V2 版本：涨跌幅预估 + 新闻分析

目标：增强金融场景复杂度。

功能范围：

- 基金当日涨跌幅预估；
- 用户组合今日预估盈亏；
- 持仓相关新闻关联；
- 每日财经摘要；
- 预估误差回测；
- 新闻影响分析 Agent。

---

## 19.4 V3 版本：Agent 评估与工程化展示

目标：完善求职展示能力。

功能范围：

- Evaluator Agent；
- Agent 评估 Dashboard；
- Prompt 版本管理；
- RAG 命中率统计；
- 工具调用成功率统计；
- 用户反馈闭环；
- Agent Trace 可视化；
- Docker 部署和项目 README 完善。

---

## 20. 验收标准

## 20.1 业务功能验收

- 用户可以完成注册登录。
- 用户可以新增、修改、删除基金持仓。
- 用户可以新增、修改、删除交易记录。
- 系统可以正确计算市值、收益和收益率。
- 系统可以查询基金基础数据和净值走势。
- 系统可以生成单只基金分析报告。
- 系统可以生成组合风险分析报告。
- 系统可以展示今日预估盈亏。

## 20.2 Agent 功能验收

- Intent Agent 能识别主要用户意图。
- Planner Agent 能生成合理任务计划。
- Router Agent 能正确路由到不同 Agent。
- Fund Data Agent 能调用基金数据工具。
- Portfolio Agent 能分析用户持仓。
- RAG Agent 能检索基金公告并生成引用。
- Risk Agent 能识别风险并进行合规审查。
- Report Agent 能整合多 Agent 结果。
- Agent Trace 能记录完整执行链路。
- 用户可以对 Agent 输出评分。

## 20.3 技术验收

- 后端接口符合 REST 风格。
- PostgreSQL 表结构设计完整。
- Redis 缓存生效。
- LangGraph 工作流可以运行。
- RAG 检索能够返回相关文档片段。
- 前端页面可以正常调用接口。
- Docker Compose 可以启动核心服务。
- 关键接口具备基础测试用例。

---

## 21. 求职展示重点

### 21.1 简历项目描述

```text
基于 LangGraph 的多 Agent 智能基金分析系统

使用 FastAPI、PostgreSQL、Redis、Vue、LangGraph 和 RAG 构建基金分析系统，支持基金持仓管理、收益统计、基金数据查询、公告检索、财经新闻分析、组合风险诊断、当日涨跌幅预估和 AI 分析报告生成。系统设计了 Intent Agent、Planner Agent、Fund Data Agent、Portfolio Agent、RAG Research Agent、Risk Agent、Report Agent 和 Evaluator Agent，通过 LangGraph 实现多 Agent 工作流编排，并支持 Tool Calling、Agent State 管理、RAG 引用溯源、执行链路追踪、用户反馈和合规审查。
```

### 21.2 面试可讲亮点

1. 为什么使用 LangGraph，而不是单轮 LLM 调用；
2. 如何设计 Agent State；
3. 如何做 Tool Calling 抽象；
4. 如何让 RAG 结果可追溯；
5. 如何处理金融场景中的合规风险；
6. 如何实现 Agent Trace；
7. 如何评估 Agent 输出质量；
8. 如何处理工具失败和降级；
9. 如何估算基金当日涨跌幅；
10. 如何进行前后端工程化部署。

---

## 22. README 推荐标题

推荐项目名称：

```text
基于 LangGraph 的多 Agent 智能基金分析系统
```

英文名称：

```text
LangGraph Multi-Agent Fund Analysis System
```

推荐 README 副标题：

```text
一个集基金持仓管理、RAG 公告检索、财经新闻分析、组合风险诊断、当日涨跌幅预估和 Agent 执行链路追踪于一体的 AI 金融分析项目。
```

---

## 23. 项目边界与限制

1. 系统不直接提供买入、卖出、加仓、清仓建议。
2. 系统不承诺基金收益。
3. 基金当日涨跌幅预估仅为模型估算。
4. 基金持仓数据存在披露滞后，估算可能存在偏差。
5. RAG 检索结果依赖已采集文档范围。
6. 新闻影响判断存在不确定性。
7. 用户应以基金公司正式公告和净值披露为准。

---

## 24. 总结

本项目建议重点突出“多 Agent + RAG + 金融数据分析 + 工程化可观测”四条主线。

从业务层面，系统覆盖基金持仓管理、收益统计、风险分析、新闻关联、公告检索和涨跌幅预估。  
从 AI 能力层面，系统覆盖意图识别、任务规划、工具调用、RAG 检索、多 Agent 协作、报告生成和合规审查。  
从工程层面，系统覆盖 FastAPI 后端、PostgreSQL 数据建模、Redis 缓存、Vue 前端、LangGraph 工作流、Agent Trace、评估指标和 Docker 部署。

该项目可以作为 AI Agent 应用开发、LLM 工程、RAG 系统、Python 后端开发和全栈开发岗位的综合展示项目。
