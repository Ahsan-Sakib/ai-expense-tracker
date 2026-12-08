"""Plain, exact messages built by the backend (no AI involved)."""

import calendar
import datetime as dt
from typing import Any


def bdt(amount: Any) -> str:
    try:
        text = f"{float(amount):,.2f}".removesuffix(".00")
    except (TypeError, ValueError):
        text = str(amount)
    return f"৳{text}"


def nice_date(iso: Any) -> str:
    try:
        return dt.date.fromisoformat(iso).strftime("%d %b %Y")
    except (TypeError, ValueError):
        return str(iso)


def describe(e: dict[str, Any]) -> str:
    return f"{e['description']} ({bdt(e['amount'])}, {e['category']}, {nice_date(e['date'])})"


def describe_changes(arguments: dict[str, Any]) -> str:
    parts = []
    for key, value in arguments.items():
        if key == "expense_id":
            continue
        if key == "amount":
            value = bdt(value)
        elif key == "date":
            value = nice_date(value)
        parts.append(f"{key.replace('_', ' ')} → {value}")
    return ", ".join(parts)


def confirmation_question(tool: str, arguments: dict[str, Any], expense: dict | None) -> str:
    if tool == "delete_expense":
        return f"Delete {expense['expense_id']}: {describe(expense)}?"
    if tool == "update_expense":
        return (
            f"Update {expense['expense_id']}: {describe(expense)}. "
            f"Change {describe_changes(arguments)}?"
        )
    return f"Add {describe(arguments)}?"


def candidates_question(query: str, expenses: list[dict[str, Any]]) -> str:
    options = "; ".join(f"{e['expense_id']} {describe(e)}" for e in expenses)
    return f'I found {len(expenses)} expenses matching "{query}": {options}. Which one do you mean?'


def error_message(code: str, message: str, details: Any = None) -> str:
    if isinstance(details, list) and details:
        problems = "; ".join(f"{d['field']} {d['message']}" for d in details)
        return f"I couldn't do that: {problems}."
    if code == "not_found":
        return "I couldn't find that expense."
    return f"I couldn't do that: {message}"


def result_message(tool: str, data: dict[str, Any]) -> str:
    """Exact summary of a tool result. Used for writes, and for reads when the AI is not used."""
    if tool == "add_expense":
        e = data["expense"]
        return f"Added {describe(e)} as {e['expense_id']}."
    if tool == "update_expense":
        e = data["expense"]
        return f"Updated {e['expense_id']}: {describe(e)}."
    if tool == "delete_expense":
        e = data["deleted"]
        return f"Deleted {e['expense_id']}: {describe(e)}."
    if tool == "get_expense":
        e = data["expense"]
        return f"{e['expense_id']}: {describe(e)}."
    if tool in ("list_expenses", "search_expenses", "get_recent_expenses"):
        n = data["count"]
        return f"Found {n} expense{'s' if n != 1 else ''}." if n else "No expenses found."
    if tool == "get_total_expense":
        return f"Total: {bdt(data['total'])} across {data['count']} expense(s)."
    if tool == "get_category_summary":
        parts = [f"{c['category']} {bdt(c['total'])}" for c in data["categories"]]
        return f"Total {bdt(data['total'])}" + (f": {', '.join(parts)}." if parts else ".")
    if tool == "get_monthly_summary":
        month = f"{calendar.month_name[data['month']]} {data['year']}"
        if not data["count"]:
            return f"No expenses in {month}."
        return (
            f"{month}: {bdt(data['total'])} across {data['count']} expenses, "
            f"average {bdt(data['average'])}. Highest: {describe(data['highest'])}."
        )
    if tool == "get_spending_trend":
        parts = [
            f"{calendar.month_abbr[int(m['month'][5:])]} {bdt(m['total'])}" for m in data["months"]
        ]
        return f"Spending by month: {', '.join(parts)}."
    return "Done."
