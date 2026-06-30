# 多 Agent 智能基金分析系统 — 后端 MVP

当前后端实现了：

- JWT 注册、登录和用户鉴权；
- 基金基础信息、净值序列和样例指标；
- 持仓 CRUD、交易 CRUD、持仓自动汇总；
- 市值、浮动盈亏、已实现盈亏、分红和累计收益；
- 基础文档切分与本地关键词 RAG 检索；
- LangGraph 单 Agent 工作流、合规检查和 Trace；
- 单只基金分析报告；
- pytest 接口测试。
- Redis 缓存与故障自动降级。
- 真实基金目录、正式历史净值与场内 ETF/LOF 行情。
- 基金当日、本周、本月、近一年、近三年表现，基金规模和关联指数涨幅。
- 用户自选基金分组、跨组移动、备注与删除。

## 启动

在项目根目录执行：

```powershell
& 'D:\python\env\fund_manager_agent_env\Scripts\python.exe' -m  background.app.main:app --reload
```

然后访问：

- Swagger：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/health>

演示账号：

```text
用户名：demo
密码：demo123456
```

内置基金、净值和文档均明确标记为演示数据，不代表实时行情。

## 测试

```powershell
& 'D:\python\env\fund_manager_agent_env\Scripts\python.exe' -m pytest background\tests -q
```

## 数据库

当前本地开发已接入 PostgreSQL。实际凭据放在 Git 忽略的 `background/.env`，模板见 `.env.example`：

```powershell
$env:FUND_DATABASE_URL='postgresql+psycopg://用户名:密码@主机:5432/fund_manager_agent'
```

自动测试使用独立临时 SQLite 数据库并禁用 Redis，不会修改本地 PostgreSQL 或 Redis 数据。后续 V1/V2 阶段可继续补充 Alembic 与 pgvector。

## Redis

本地配置：

```text
FUND_REDIS_URL=redis://127.0.0.1:6379/0
FUND_CACHE_PREFIX=fund-manager
```

当前缓存基金信息、净值、组合摘要、持仓列表、RAG 查询与基金报告。持仓和交易变更会主动清除对应组合缓存；Redis 不可用时接口自动回退到数据库。

## 真实基金数据

- `GET /api/market/funds/search`：按代码、名称或拼音搜索真实基金目录；
- `POST /api/funds/{fund_code}/sync`：同步指定基金正式历史净值；
- `POST /api/market/sync-held-funds`：同步当前用户全部持仓基金；
- `GET /api/market/funds/{fund_code}/quote`：查询场内 ETF/LOF 真实成交行情。
- `GET /api/market/benchmarks/{benchmark_code}/history`：查询沪深300、创业板、深证和上证指数历史曲线，支持 `1m/3m/6m/1y/3y`。

普通开放式基金没有盘中真实成交价格，系统只展示收盘后正式净值；不会用估算值冒充正式净值。

## 自选基金

- `GET /api/watchlist/groups`：查询分组及组内基金；
- `POST /api/watchlist/groups`：创建分组；
- `PUT/DELETE /api/watchlist/groups/{group_id}`：修改或删除分组；
- `POST /api/watchlist/groups/{group_id}/funds`：加入自选基金；
- `PUT/DELETE /api/watchlist/items/{item_id}`：移动、备注或移除自选基金。
