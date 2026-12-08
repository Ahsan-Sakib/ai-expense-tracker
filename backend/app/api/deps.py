from fastapi import Request

from app.ai.client import AIClient
from app.mcp.client import MCPClient
from app.services.chat import ChatService


def get_mcp(request: Request) -> MCPClient:
    return request.app.state.mcp


def get_ai(request: Request) -> AIClient:
    return request.app.state.ai


def get_chat(request: Request) -> ChatService:
    return request.app.state.chat
