# LangGraph Studio 可视化使用说明

## 1. 当前项目的 Studio 入口

项目根目录已新增：

```text
langgraph.json
```

它指向：

```text
background/app/agents/studio_graph.py:studio_agent_graph
```

这个 graph 是专门给 LangGraph Studio 用的，会展示完整多 Agent 链路：

```text
bootstrap
  ↓
memory
  ↓
intent
  ↓
planner
  ↓
fund_data
  ↓
portfolio
  ↓
market_news
  ↓
rag
  ↓
risk
  ↓
report
  ↓
memory_write
  ↓
finalize
```

`bootstrap` 会自动创建 `AgentTrace`，所以你在 Studio 里不用手动准备 `trace_id`。

`memory` 会读取短期会话记忆和长期用户记忆；`memory_write` 会在本轮结束后沉淀长期记忆。

## 2. 安装 LangGraph CLI

在后端虚拟环境里执行：

```powershell
cd F:\project\fund_manager_agent
D:\python\env\fund_manager_agent_env\Scripts\Activate.ps1
pip install -r background\requirements.txt
pip install -U "langgraph-cli[inmem]"
```

如果你的 PowerShell 不允许执行激活脚本，可以直接用：

```powershell
D:\python\env\fund_manager_agent_env\Scripts\python.exe -m pip install -r background\requirements.txt
D:\python\env\fund_manager_agent_env\Scripts\python.exe -m pip install -U "langgraph-cli[inmem]"
```

## 3. 启动前置服务

Studio 会真实执行你的工具链，所以这些服务要按需可用：

- PostgreSQL：`localhost:5432`
- Redis：`127.0.0.1:6379`
- Ollama embedding：如果 RAG 检索会用到 embedding
- DeepSeek LLM：如果需要 ReportAgent 真正生成回答

如果某个服务没启动，系统会明确报错，不会自动替换成假模块。

如果数据库是新的，建议先启动一次 FastAPI 后端，让表结构和 demo 用户初始化完成。

## 4. 启动 Studio

在项目根目录执行：

```powershell
cd F:\project\fund_manager_agent
langgraph dev
```

启动后终端会输出一个 Studio 地址。按终端提示打开即可。

## 5. Studio 输入示例

选择 graph：

```text
fund_agent
```

Input JSON 示例：

```json
{
  "message": "分析一下005827最近表现，并结合RAG资料说明风险",
  "username": "demo",
  "session_id": "studio"
}
```

也可以直接传真实用户 ID：

```json
{
  "message": "我的组合今天预估盈亏是多少",
  "user_id": "你的用户ID",
  "session_id": "studio"
}
```

## 6. 常见问题

### 6.1 找不到 demo 用户

先启动一次后端，让 `seed_database()` 执行：

```powershell
cd F:\project\fund_manager_agent
D:\python\env\fund_manager_agent_env\Scripts\python.exe -m uvicorn app.main:app --app-dir background --reload
```

然后重新运行：

```powershell
langgraph dev
```

### 6.2 大模型调用失败

这是正常错误，不会回退模板。检查：

- `background/.env`
- `FUND_LLM_PROVIDER`
- `FUND_LLM_BASE_URL`
- `FUND_LLM_MODEL`
- `FUND_LLM_API_KEY`

### 6.3 RAG / embedding 报错

检查 Ollama 和 embedding 模型：

```powershell
ollama list
```

需要有：

```text
qwen3-embedding:0.6b
```

如果出现：

```text
LangChain embedding query 调用失败；provider=ollama；model=qwen3-embedding:0.6b；原因： (status code: 502)
```

优先检查两件事：

1. 本地请求是否被代理拦截。后端代码已经为本地 Ollama 设置 `NO_PROXY/no_proxy=127.0.0.1,localhost,::1`，并在支持的 `langchain-ollama` 版本中使用 `trust_env=False`。
2. Ollama 是否能直接返回 embedding。

直接测试 Ollama：

```powershell
Invoke-RestMethod `
  -Uri http://127.0.0.1:11434/api/embed `
  -Method Post `
  -ContentType 'application/json' `
  -Body '{"model":"qwen3-embedding:0.6b","input":["测试基金风险"]}'
```

如果这个命令也返回 502，问题在 Ollama 服务或模型加载，不在 LangGraph/LangChain。请检查：

- Ollama 是否正在运行；
- `ollama list` 是否能看到 `qwen3-embedding:0.6b`；
- `ollama pull qwen3-embedding:0.6b` 是否成功；
- 系统代理是否拦截了 `127.0.0.1:11434`；
- Ollama 日志中是否有模型加载失败或内存不足。

### 6.4 Python 无法运行

如果出现：

```text
python.exe 无法运行：指定的登录会话不存在
```

这是当前 Windows 登录会话/解释器环境问题，不是 LangGraph 代码逻辑问题。需要重新打开终端、重启 IDE，或重新激活虚拟环境后再试。
