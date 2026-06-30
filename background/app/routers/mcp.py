from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from ..config import settings
from ..dependencies import get_current_user
from ..models import User
from ..tools.mcp_runtime import MCP_PROTOCOL_VERSION, MCPProtocolError, build_mcp_runtime


router = APIRouter(prefix="/mcp", tags=["mcp"])


class MCPJsonRpcRequest(BaseModel):
    jsonrpc: str = Field(default="2.0")
    id: str | int | None = None
    method: str
    params: dict[str, Any] | None = None


def _success(request_id: str | int | None, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: str | int | None, code: int, message: str, data: Any | None = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


def _initialize_result() -> dict[str, Any]:
    return {
        "protocolVersion": MCP_PROTOCOL_VERSION,
        "capabilities": {
            "tools": {
                "listChanged": False,
            },
        },
        "serverInfo": {
            "name": "fund-manager-agent",
            "title": settings.app_title,
            "version": settings.app_version,
        },
    }


@router.get("/tools")
def list_mcp_tools(current_user: User = Depends(get_current_user)):
    """便于前端调试的 MCP tools/list 快捷接口。"""

    return {"tools": build_mcp_runtime(user_id=current_user.id).list_tools(), "nextCursor": None}


@router.post("")
def mcp_rpc(
    payload: MCPJsonRpcRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
):
    if payload.jsonrpc != "2.0":
        return _error(payload.id, -32600, "Invalid Request: jsonrpc must be '2.0'")

    # JSON-RPC notification：MCP 客户端初始化后可能发送 notifications/initialized。
    if payload.id is None and payload.method.startswith("notifications/"):
        response.status_code = 202
        return None

    params = payload.params or {}
    runtime = build_mcp_runtime(user_id=current_user.id)

    try:
        if payload.method == "initialize":
            return _success(payload.id, _initialize_result())
        if payload.method == "ping":
            return _success(payload.id, {})
        if payload.method == "tools/list":
            return _success(payload.id, {"tools": runtime.list_tools(), "nextCursor": None})
        if payload.method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments") or {}
            result = runtime.call_tool(name=name, arguments=arguments)
            return _success(payload.id, result)
        return _error(payload.id, -32601, f"Method not found: {payload.method}")
    except MCPProtocolError as exc:
        return _error(payload.id, exc.code, exc.message, exc.data)
    except RuntimeError as exc:
        return _error(payload.id, -32603, str(exc))
    except Exception as exc:
        return _error(payload.id, -32603, str(exc))
