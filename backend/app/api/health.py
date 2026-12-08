from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app import __version__
from app.api.deps import get_mcp
from app.mcp.client import MCPClient

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    mcp_server: Literal["ok", "unavailable"]


@router.get("/health", response_model=HealthResponse)
async def health(mcp: Annotated[MCPClient, Depends(get_mcp)]) -> HealthResponse:
    mcp_ok = await mcp.ping()
    return HealthResponse(
        status="ok" if mcp_ok else "degraded",
        service="expense-tracker-backend",
        version=__version__,
        mcp_server="ok" if mcp_ok else "unavailable",
    )
