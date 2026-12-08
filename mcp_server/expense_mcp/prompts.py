import datetime as dt
import json
from typing import Any

from mcp.server.mcpserver import MCPServer

from expense_mcp import analytics
from expense_mcp.spreadsheet import ExpenseRepository
from expense_mcp.spreadsheet.models import Expense

MAX_TRANSACTIONS = 200
RULES = (
    "Use only the data below; never invent transactions or amounts. "
    "Amounts are in Bangladeshi Taka (BDT, ৳). "
    "If there are no expenses in the data, say so plainly."
)


def build_prompt(task: str, data: dict[str, Any]) -> str:
    return f"{task}\n\n{RULES}\n\nData:\n```json\n{json.dumps(data, indent=2)}\n```"


def transactions(expenses: list[Expense]) -> dict[str, Any]:
    shown = expenses[:MAX_TRANSACTIONS]
    return {
        "transactions_shown": len(shown),
        "transactions_total": len(expenses),
        "transactions": [analytics.to_json(e) for e in shown],
    }


def register_prompts(mcp: MCPServer, repo: ExpenseRepository) -> None:
    @mcp.prompt()
    def expense_analysis(start_date: str | None = None, end_date: str | None = None) -> str:
        """Analyze expenses and identify spending patterns."""
        expenses = repo.find(start_date, end_date)
        data = {**analytics.summarize(expenses), **transactions(expenses)}
        data["start_date"], data["end_date"] = start_date, end_date
        return build_prompt(
            "Analyze these expenses. Identify spending patterns: the biggest categories, "
            "recurring expenses, and how spending is spread over time.",
            data,
        )

    @mcp.prompt()
    def monthly_report(year: int, month: int) -> str:
        """Generate a monthly expense report."""
        start, end = analytics.month_range(year, month)
        expenses = repo.find(start, end)
        data = {**analytics.summarize(expenses, start, end), **transactions(expenses)}
        return build_prompt(
            f"Write a clear monthly expense report for {start:%B %Y}: total, number of "
            "transactions, category breakdown, highest expense and average transaction.",
            data,
        )

    @mcp.prompt()
    def budget_advisor(monthly_budget: float | None = None) -> str:
        """Analyze spending and give practical budget recommendations."""
        today = repo.today()
        months = []
        for year, month in [*analytics.previous_months(today, 3), (today.year, today.month)]:
            start, end = analytics.month_range(year, month)
            months.append(analytics.summarize(repo.find(start, end), start, end))
        data = {"today": today.isoformat(), "monthly_budget": monthly_budget, "months": months}
        return build_prompt(
            "Review the last three months and the current month (still in progress). "
            "Give 3-5 practical, specific budget recommendations"
            + (" against the user's monthly budget." if monthly_budget else "."),
            data,
        )

    @mcp.prompt()
    def unusual_expense_detection(days: int = 90) -> str:
        """Identify unusually large or unexpected transactions."""
        end = repo.today()
        start = end - dt.timedelta(days=days - 1)
        expenses = repo.find(start, end)
        data = {
            **analytics.summarize(expenses, start, end),
            "flagged_by_rule": analytics.unusual_expenses(expenses),
            "rule": "amount >= 3x the median of its category (categories with 3+ records)",
            **transactions(expenses),
        }
        return build_prompt(
            "Identify unusually large or unexpected transactions in this history. Start from "
            "the flagged items, explain why each stands out, and mention any others you notice.",
            data,
        )

    @mcp.prompt()
    def spending_summary(start_date: str, end_date: str) -> str:
        """Summarize expenses over a period."""
        expenses = repo.find(start_date, end_date)
        data = {
            **analytics.summarize(expenses),
            "start_date": start_date,
            "end_date": end_date,
            "days": analytics.daily_totals(expenses),
        }
        return build_prompt(
            f"Summarize spending from {start_date} to {end_date} in a few short sentences.",
            data,
        )
