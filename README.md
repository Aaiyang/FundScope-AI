# FundScope AI — 多 Agent 智能基金分析系统 MVP

项目已实现 FastAPI + LangGraph 后端和 Vue 3 前端，本地开发环境已接入 PostgreSQL 与 Redis。内置基金、净值与研究文档均明确标记为演示数据。

当前前端包含组合总览、持仓管理、交易记录、基金研究、自选分组、资讯影响、任务与提醒、RAG 文档库、AI 研究助手、Agent Trace 和 Agent 监控 Dashboard。组合与自选表格展示当日、本周、本月、近一年、近三年表现及基金规模。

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
