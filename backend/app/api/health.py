from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app import __version__
from app.ai.client import AIClient
from app.api.deps import get_ai, get_mcp
from app.mcp.client import MCPClient

router = APIRouter(tags=["health"])

Status = Literal["ok", "unavailable"]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    mcp_server: Status
    ai_api: Status


@router.get("/health", response_model=HealthResponse)
async def health(
    mcp: Annotated[MCPClient, Depends(get_mcp)], ai: Annotated[AIClient, Depends(get_ai)]
) -> HealthResponse:
    mcp_ok = await mcp.ping()
    ai_ok = await ai.is_available()
    return HealthResponse(
        status="ok" if mcp_ok and ai_ok else "degraded",
        service="expense-tracker-backend",
        version=__version__,
        mcp_server="ok" if mcp_ok else "unavailable",
        ai_api="ok" if ai_ok else "unavailable",
    )
