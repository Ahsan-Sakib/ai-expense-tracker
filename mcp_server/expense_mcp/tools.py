import json
from contextlib import contextmanager
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from expense_mcp import analytics
from expense_mcp.spreadsheet import ExpenseRepository
from expense_mcp.spreadsheet.errors import ExpenseError

Date = Annotated[str, Field(description="ISO date YYYY-MM-DD")]
OptionalDate = Annotated[str | None, Field(description="ISO date YYYY-MM-DD")]
Category = Annotated[
    str, Field(description="Food, Transport, Shopping, Bills, Health, Entertainment or Other")
]
OptionalCategory = Annotated[
    str | None,
    Field(description="Food, Transport, Shopping, Bills, Health, Entertainment or Other"),
]
PaymentMethod = Annotated[str, Field(description="Cash, Card, Mobile Banking or Other")]
ExpenseId = Annotated[str, Field(description="Expense ID such as EXP-001")]

READ_ONLY = ToolAnnotations(read_only_hint=True)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False)
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True)


@contextmanager
def tool_errors():
    """Turn repository errors into MCP tool errors with a JSON body: {"code", "message", ...}."""
    try:
        yield
    except ExpenseError as e:
        raise ToolError(json.dumps(e.to_dict())) from None


def register_tools(mcp: MCPServer, repo: ExpenseRepository) -> None:
    @mcp.tool(annotations=WRITE)
    def add_expense(
        date: Date,
        amount: Annotated[float, Field(description="Amount greater than 0")],
        category: Category,
        description: str,
        currency: str = "BDT",
        payment_method: PaymentMethod = "Cash",
    ) -> dict[str, Any]:
        """Add a new expense."""
        with tool_errors():
            expense = repo.add(
                {
                    "date": date,
                    "amount": amount,
                    "currency": currency,
                    "category": category,
                    "description": description,
                    "payment_method": payment_method,
                }
            )
        return {"expense": analytics.to_json(expense)}

    @mcp.tool(annotations=READ_ONLY)
    def list_expenses(
        start_date: OptionalDate = None,
        end_date: OptionalDate = None,
        category: OptionalCategory = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """List expenses, newest first, optionally filtered by date range and category."""
        with tool_errors():
            expenses = repo.list_expenses(
                {
                    "start_date": start_date,
                    "end_date": end_date,
                    "category": category,
                    "limit": limit,
                }
            )
        return {"count": len(expenses), "expenses": [analytics.to_json(e) for e in expenses]}

    @mcp.tool(annotations=READ_ONLY)
    def get_expense(expense_id: ExpenseId) -> dict[str, Any]:
        """Get one expense by its ID."""
        with tool_errors():
            expense = repo.get(expense_id)
        return {"expense": analytics.to_json(expense)}

    @mcp.tool(annotations=WRITE)
    def update_expense(
        expense_id: ExpenseId,
        date: OptionalDate = None,
        amount: float | None = None,
        category: OptionalCategory = None,
        description: str | None = None,
        payment_method: Annotated[
            str | None, Field(description="Cash, Card, Mobile Banking or Other")
        ] = None,
    ) -> dict[str, Any]:
        """Update an existing expense. Only the fields you provide are changed."""
        changes = {
            "date": date,
            "amount": amount,
            "category": category,
            "description": description,
            "payment_method": payment_method,
        }
        changes = {k: v for k, v in changes.items() if v is not None}
        with tool_errors():
            previous = repo.get(expense_id)
            updated = repo.update(expense_id, changes)
        return {"expense": analytics.to_json(updated), "previous": analytics.to_json(previous)}

    @mcp.tool(annotations=DESTRUCTIVE)
    def delete_expense(
        expense_id: ExpenseId,
        confirm: Annotated[
            bool, Field(description="Must be true, and only after the user explicitly confirmed")
        ] = False,
    ) -> dict[str, Any]:
        """Delete an expense. Requires confirm=true after explicit user confirmation."""
        if not confirm:
            raise ToolError(
                json.dumps(
                    {
                        "code": "confirmation_required",
                        "message": "Ask the user to confirm, then call again with confirm=true",
                    }
                )
            )
        with tool_errors():
            deleted = repo.delete(expense_id)
        return {"deleted": analytics.to_json(deleted)}

    @mcp.tool(annotations=READ_ONLY)
    def search_expenses(
        query: Annotated[str, Field(description="Words to find in description or category")],
        start_date: OptionalDate = None,
        end_date: OptionalDate = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Search expenses by description, category and date. All words must match."""
        with tool_errors():
            expenses = repo.search(
                {"query": query, "start_date": start_date, "end_date": end_date, "limit": limit}
            )
        return {"count": len(expenses), "expenses": [analytics.to_json(e) for e in expenses]}

    @mcp.tool(annotations=READ_ONLY)
    def get_total_expense(
        start_date: OptionalDate = None,
        end_date: OptionalDate = None,
        category: OptionalCategory = None,
    ) -> dict[str, Any]:
        """Total amount spent, optionally for a date range and/or category."""
        with tool_errors():
            expenses = repo.find(start_date, end_date, category)
        return {
            "start_date": start_date,
            "end_date": end_date,
            "category": category,
            "currency": "BDT",
            "total": float(analytics.total(expenses)),
            "count": len(expenses),
        }

    @mcp.tool(annotations=READ_ONLY)
    def get_category_summary(
        start_date: OptionalDate = None, end_date: OptionalDate = None
    ) -> dict[str, Any]:
        """Spending per category for a date range."""
        with tool_errors():
            expenses = repo.find(start_date, end_date)
        return {
            "start_date": start_date,
            "end_date": end_date,
            "currency": "BDT",
            "total": float(analytics.total(expenses)),
            "count": len(expenses),
            "categories": analytics.category_breakdown(expenses),
        }

    @mcp.tool(annotations=READ_ONLY)
    def get_monthly_summary(
        year: Annotated[int, Field(description="For example 2026")],
        month: Annotated[int, Field(description="1-12")],
    ) -> dict[str, Any]:
        """Total, count, category breakdown, highest, average and daily totals for one month."""
        with tool_errors():
            start, end = analytics.month_range(year, month)
            expenses = repo.find(start, end)
        return {
            "year": year,
            "month": month,
            **analytics.summarize(expenses, start, end),
            "daily": analytics.daily_totals(expenses),
        }

    @mcp.tool(annotations=READ_ONLY)
    def get_spending_trend(
        months: Annotated[int, Field(ge=1, le=24, description="How many months, 1-24")] = 6,
    ) -> dict[str, Any]:
        """Total spent in each of the last N months (including this month), oldest first."""
        periods = analytics.last_months(repo.today(), months)
        start = analytics.month_range(*periods[0])[0]
        end = analytics.month_range(*periods[-1])[1]
        with tool_errors():
            expenses = repo.find(start, end)
        return {"currency": "BDT", "months": analytics.spending_trend(expenses, periods)}

    @mcp.tool(annotations=READ_ONLY)
    def get_recent_expenses(limit: Annotated[int, Field(ge=1, le=100)] = 5) -> dict[str, Any]:
        """The most recent expenses, newest first."""
        with tool_errors():
            expenses = repo.list_expenses({"limit": limit})
        return {"count": len(expenses), "expenses": [analytics.to_json(e) for e in expenses]}
