from fastapi import Request

from app.mcp.client import MCPClient


def get_mcp(request: Request) -> MCPClient:
    return request.app.state.mcp
