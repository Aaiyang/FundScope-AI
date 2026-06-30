from __future__ import annotations

"""兼容模块。

旧版本从 app.agents.workflow 导入 run_agent。严格工程化后，真实 LangGraph
编排入口已经迁移到 app.agents.graph；本文件只保留向后兼容导出。
"""

from .graph import agent_graph, build_graph, run_agent
from .nodes import classify_intent
from .state import AGENT_ORDER, AgentState

__all__ = [
    "AGENT_ORDER",
    "AgentState",
    "agent_graph",
    "build_graph",
    "classify_intent",
    "run_agent",
]
