from fastapi import Request

from app.ai.client import AIClient
from app.mcp.client import MCPClient
from app.services.intent import IntentClassifier


def get_mcp(request: Request) -> MCPClient:
    return request.app.state.mcp


def get_ai(request: Request) -> AIClient:
    return request.app.state.ai


def get_classifier(request: Request) -> IntentClassifier:
    return request.app.state.classifier
