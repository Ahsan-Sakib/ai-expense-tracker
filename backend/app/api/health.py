"""Liveness endpoint. Dependency checks (MCP server, AI API) are added in Milestones 4 and 5."""

from fastapi import APIRouter
from pydantic import BaseModel

from app import __version__

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", service="expense-tracker-backend", version=__version__)
