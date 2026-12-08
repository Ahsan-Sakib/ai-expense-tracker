import datetime as dt
from typing import Any

from mcp.server.mcpserver import MCPServer

from expense_mcp import analytics
from expense_mcp.spreadsheet import ExpenseRepository
from expense_mcp.spreadsheet.models import Category, PaymentMethod

JSON = "application/json"
RECENT_COUNT = 10


def register_resources(mcp: MCPServer, repo: ExpenseRepository) -> None:
    def monthly(year: int, month: int) -> dict[str, Any]:
        start, end = analytics.month_range(year, month)
        expenses = repo.find(start, end)
        return {
            "year": year,
            "month": month,
            **analytics.summarize(expenses, start, end),
            "daily": analytics.daily_totals(expenses),
        }

    @mcp.resource("expense://all", mime_type=JSON)
    def all_expenses() -> dict[str, Any]:
        """Every expense, newest first."""
        expenses = repo.all_expenses()
        return {"count": len(expenses), "expenses": [analytics.to_json(e) for e in expenses]}

    @mcp.resource("expense://recent", mime_type=JSON)
    def recent_expenses() -> dict[str, Any]:
        """The 10 most recent expenses."""
        expenses = repo.list_expenses({"limit": RECENT_COUNT})
        return {"count": len(expenses), "expenses": [analytics.to_json(e) for e in expenses]}

    @mcp.resource("expense://summary/monthly", mime_type=JSON)
    def current_month_summary() -> dict[str, Any]:
        """Summary of the current month."""
        today = repo.today()
        return monthly(today.year, today.month)

    @mcp.resource("expense://summary/monthly/{year}/{month}", mime_type=JSON)
    def month_summary(year: int, month: int) -> dict[str, Any]:
        """Summary of any month."""
        return monthly(year, month)

    @mcp.resource("expense://summary/weekly", mime_type=JSON)
    def weekly_summary() -> dict[str, Any]:
        """Summary of the last 7 days, including today."""
        end = repo.today()
        start = end - dt.timedelta(days=6)
        expenses = repo.find(start, end)
        return {
            **analytics.summarize(expenses, start, end),
            "days": analytics.daily_totals(expenses),
        }

    @mcp.resource("expense://categories", mime_type=JSON)
    def categories() -> dict[str, Any]:
        """Allowed categories and payment methods, with all-time spending per category."""
        return {
            "currency": "BDT",
            "categories": [c.value for c in Category],
            "payment_methods": [p.value for p in PaymentMethod],
            "spending": analytics.category_breakdown(repo.all_expenses()),
        }

    @mcp.resource("expense://statistics", mime_type=JSON)
    def statistics() -> dict[str, Any]:
        """All-time statistics and monthly totals."""
        scan = repo.scan()
        expenses = scan.expenses
        dates = [e.date for e in expenses]
        lowest = min(expenses, key=lambda e: e.amount, default=None)
        return {
            **analytics.summarize(expenses),
            "lowest": analytics.to_json(lowest) if lowest else None,
            "first_date": min(dates).isoformat() if dates else None,
            "last_date": max(dates).isoformat() if dates else None,
            "monthly_totals": analytics.monthly_totals(expenses),
            "malformed_rows": len(scan.invalid_rows),
        }

    @mcp.resource("expense://expenses/{expense_id}", mime_type=JSON)
    def expense(expense_id: str) -> dict[str, Any]:
        """One expense by ID."""
        return analytics.to_json(repo.get(expense_id))
