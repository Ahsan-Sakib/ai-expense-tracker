"""Read-only expense endpoints for the app's history and summary screens (all through MCP)."""

import datetime as dt
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_mcp
from app.mcp.client import MCPClient

router = APIRouter(prefix="/expenses", tags=["expenses"])

Mcp = Annotated[MCPClient, Depends(get_mcp)]


@router.get("")
async def list_expenses(
    mcp: Mcp,
    start_date: dt.date | None = None,
    end_date: dt.date | None = None,
    category: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> dict[str, Any]:
    args = {
        "start_date": start_date.isoformat() if start_date else None,
        "end_date": end_date.isoformat() if end_date else None,
        "category": category,
        "limit": limit,
    }
    return await mcp.call_tool("list_expenses", {k: v for k, v in args.items() if v is not None})


@router.get("/summary")
async def monthly_summary(
    mcp: Mcp,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
) -> dict[str, Any]:
    today = dt.date.today()
    return await mcp.call_tool(
        "get_monthly_summary", {"year": year or today.year, "month": month or today.month}
    )


@router.get("/trend")
async def spending_trend(
    mcp: Mcp, months: Annotated[int, Query(ge=1, le=24)] = 6
) -> dict[str, Any]:
    return await mcp.call_tool("get_spending_trend", {"months": months})


@router.get("/{expense_id}")
async def get_expense(mcp: Mcp, expense_id: str) -> dict[str, Any]:
    return (await mcp.call_tool("get_expense", {"expense_id": expense_id}))["expense"]
