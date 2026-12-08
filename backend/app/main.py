"""FastAPI application.

Run:  cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8100 --reload
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api import health
from app.config import Settings, get_settings
from app.mcp.client import MCPClient, MCPClientError

log = logging.getLogger(__name__)


def create_mcp_client(settings: Settings) -> MCPClient:
    return MCPClient(
        str(settings.mcp_server_url),
        allowed_tools=settings.allowed_tools,
        timeout=settings.mcp_timeout_seconds,
        cache_seconds=settings.mcp_cache_seconds,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await app.state.mcp.discover()
    except MCPClientError as e:
        log.warning("MCP discovery at startup failed (will retry on first use): %s", e.message)
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = FastAPI(title="AI Expense Tracker API", version=__version__, lifespan=lifespan)
    app.state.mcp = create_mcp_client(settings)
    app.include_router(health.router)
    return app


app = create_app()
