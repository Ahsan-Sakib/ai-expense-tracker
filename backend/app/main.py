"""FastAPI application.

Run:  cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8100 --reload
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.ai.client import AIClient
from app.api import chat, expenses, health
from app.api.errors import register_error_handlers
from app.config import Settings, get_settings
from app.mcp.client import MCPClient, MCPClientError
from app.services.chat import ChatService
from app.services.confirmations import ConfirmationStore
from app.services.conversation import ConversationStore
from app.services.intent import IntentClassifier

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await app.state.mcp.discover()
    except MCPClientError as e:
        log.warning("MCP discovery at startup failed (will retry on first use): %s", e.message)
    yield
    await app.state.ai.close()


def create_app(settings: Settings | None = None, ai: AIClient | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = FastAPI(title="AI Expense Tracker API", version=__version__, lifespan=lifespan)

    app.state.mcp = MCPClient(
        str(settings.mcp_server_url),
        allowed_tools=settings.allowed_tools,
        timeout=settings.mcp_timeout_seconds,
        cache_seconds=settings.mcp_cache_seconds,
    )
    app.state.ai = ai or AIClient(
        str(settings.ai_api_base_url),
        model=settings.ai_model,
        effort=settings.ai_effort,
        timeout=settings.ai_timeout_seconds,
        connect_timeout=settings.ai_connect_timeout_seconds,
    )
    classifier = IntentClassifier(app.state.ai, app.state.mcp)
    app.state.chat = ChatService(
        classifier,
        app.state.mcp,
        app.state.ai,
        ConversationStore(settings.conversation_max_messages, settings.conversation_max_count),
        ConfirmationStore(settings.confirmation_ttl_seconds),
        ai_replies=settings.ai_replies,
    )

    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(chat.router)
    app.include_router(expenses.router)
    return app


app = create_app()
