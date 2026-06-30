from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from .langchain_registry import LangChainToolRegistry, build_tool_registry


MCP_PROTOCOL_VERSION = "2025-06-18"


class MCPProtocolError(Exception):
    """MCP / JSON-RPC 协议层错误。"""

    def __init__(self, code: int, message: str, data: Any | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


@dataclass(frozen=True)
class MCPToolRuntimeContext:
    user_id: str | None = None


class MCPToolRuntime:
    """MCP 工具运行时。

    职责边界：
    - MCP Runtime：负责 tools/list、tools/call 协议形态；
    - LangChain Registry：负责标准 LangChain Tool、Pydantic 入参校验；
    - agent_tools.py：负责真实业务实现。
    """

    def __init__(self, context: MCPToolRuntimeContext | None = None) -> None:
        self.context = context or MCPToolRuntimeContext()
        self._langchain_registry: LangChainToolRegistry = build_tool_registry(user_id=self.context.user_id)

    def list_tools(self) -> list[dict[str, Any]]:
        return [_mcp_tool_definition(tool) for tool in self._langchain_registry.tools]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        if not name:
            raise MCPProtocolError(-32602, "tools/call 缺少工具名称 name")
        args = arguments or {}
        if not isinstance(args, dict):
            raise MCPProtocolError(-32602, "tools/call 的 arguments 必须是对象")

        try:
            result = self._langchain_registry.invoke(name, **args)
        except KeyError as exc:
            raise MCPProtocolError(-32602, f"Unknown tool: {name}") from exc
        except TypeError as exc:
            raise MCPProtocolError(-32602, f"Invalid arguments for tool {name}: {exc}") from exc
        except ValueError as exc:
            raise MCPProtocolError(-32602, f"Invalid arguments for tool {name}: {exc}") from exc
        except RuntimeError:
            raise
        except Exception as exc:
            return _mcp_tool_result(
                {
                    "tool": name,
                    "status": "failed",
                    "error": str(exc),
                },
                is_error=True,
            )

        status = result.get("status") if isinstance(result, dict) else "success"
        is_error = status in {"failed", "reserved", "disabled"}
        return _mcp_tool_result(result, is_error=is_error)

    def invoke(self, name: str, **arguments: Any) -> dict[str, Any]:
        """供 Agent 节点使用的结构化调用入口。

        Agent 仍然拿到原来的业务 dict，但实际调用已经经过 MCP tools/call。
        """

        mcp_result = self.call_tool(name, arguments)
        structured = mcp_result.get("structuredContent")
        if isinstance(structured, dict):
            return structured
        return {
            "tool": name,
            "status": "failed" if mcp_result.get("isError") else "success",
            "data": structured,
        }


def _mcp_tool_definition(tool: Any) -> dict[str, Any]:
    return {
        "name": tool.name,
        "title": tool.name,
        "description": getattr(tool, "description", "") or "",
        "inputSchema": _input_schema_for_tool(tool),
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
        },
    }


def _input_schema_for_tool(tool: Any) -> dict[str, Any]:
    schema_model = getattr(tool, "args_schema", None)
    if schema_model is None:
        return {"type": "object", "properties": {}}
    if isinstance(schema_model, type) and issubclass(schema_model, BaseModel):
        if hasattr(schema_model, "model_json_schema"):
            return schema_model.model_json_schema()
        return schema_model.schema()
    if hasattr(schema_model, "model_json_schema"):
        return schema_model.model_json_schema()
    if hasattr(schema_model, "schema"):
        return schema_model.schema()
    return {"type": "object", "properties": {}}


def _mcp_tool_result(result: Any, *, is_error: bool) -> dict[str, Any]:
    text = json.dumps(result, ensure_ascii=False, default=str)
    return {
        "content": [
            {
                "type": "text",
                "text": text,
            }
        ],
        "structuredContent": result,
        "isError": is_error,
    }


def build_mcp_runtime(user_id: str | None = None) -> MCPToolRuntime:
    return MCPToolRuntime(MCPToolRuntimeContext(user_id=user_id))


def mcp_tools_list(user_id: str | None = None) -> dict[str, Any]:
    return {"tools": build_mcp_runtime(user_id=user_id).list_tools(), "nextCursor": None}


def mcp_tools_call(user_id: str | None, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    return build_mcp_runtime(user_id=user_id).call_tool(name, arguments)


__all__ = [
    "MCP_PROTOCOL_VERSION",
    "MCPProtocolError",
    "MCPToolRuntime",
    "MCPToolRuntimeContext",
    "build_mcp_runtime",
    "mcp_tools_list",
    "mcp_tools_call",
]
