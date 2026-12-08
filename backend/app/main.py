"""FastAPI application.

Run:  cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8100 --reload
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.ai.client import AIClient
from app.api import health
from app.config import Settings, get_settings
from app.mcp.client import MCPClient, MCPClientError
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


def create_app(settings: Settings | None = None) -> FastAPI:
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
    app.state.ai = AIClient(
        str(settings.ai_api_base_url),
        model=settings.ai_model,
        effort=settings.ai_effort,
        timeout=settings.ai_timeout_seconds,
        connect_timeout=settings.ai_connect_timeout_seconds,
    )
    app.state.conversations = ConversationStore(
        settings.conversation_max_messages, settings.conversation_max_count
    )
    app.state.classifier = IntentClassifier(app.state.ai, app.state.mcp, app.state.conversations)

    app.include_router(health.router)
    return app


app = create_app()
