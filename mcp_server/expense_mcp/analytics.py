import calendar
import datetime as dt
from collections import defaultdict
from decimal import Decimal
from statistics import median
from typing import Any

from expense_mcp.spreadsheet.errors import InvalidExpenseError
from expense_mcp.spreadsheet.models import Expense


def to_json(expense: Expense) -> dict[str, Any]:
    return expense.model_dump(mode="json")


def total(expenses: list[Expense]) -> Decimal:
    return sum((e.amount for e in expenses), Decimal("0"))


def category_breakdown(expenses: list[Expense]) -> list[dict[str, Any]]:
    grand_total = total(expenses)
    groups: dict[str, list[Expense]] = defaultdict(list)
    for e in expenses:
        groups[e.category.value].append(e)

    rows = []
    for category, items in groups.items():
        category_total = total(items)
        rows.append(
            {
                "category": category,
                "total": float(category_total),
                "count": len(items),
                "percentage": round(float(category_total / grand_total * 100), 1),
            }
        )
    return sorted(rows, key=lambda r: r["total"], reverse=True)


def summarize(
    expenses: list[Expense], start: dt.date | None = None, end: dt.date | None = None
) -> dict[str, Any]:
    grand_total = total(expenses)
    highest = max(expenses, key=lambda e: e.amount, default=None)
    average = grand_total / len(expenses) if expenses else Decimal("0")
    return {
        "start_date": start.isoformat() if start else None,
        "end_date": end.isoformat() if end else None,
        "currency": "BDT",
        "total": float(grand_total),
        "count": len(expenses),
        "average": float(average.quantize(Decimal("0.01"))),
        "highest": to_json(highest) if highest else None,
        "categories": category_breakdown(expenses),
    }


def month_range(year: int, month: int) -> tuple[dt.date, dt.date]:
    if not 2000 <= year <= 2100 or not 1 <= month <= 12:
        raise InvalidExpenseError(
            "Invalid month",
            details=[{"field": "year/month", "message": "year 2000-2100, month 1-12"}],
        )
    last_day = calendar.monthrange(year, month)[1]
    return dt.date(year, month, 1), dt.date(year, month, last_day)


def previous_months(today: dt.date, count: int) -> list[tuple[int, int]]:
    """The `count` months before today's month, oldest first."""
    year, month = today.year, today.month
    months = []
    for _ in range(count):
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
        months.append((year, month))
    return list(reversed(months))


def last_months(today: dt.date, count: int) -> list[tuple[int, int]]:
    """The `count` months up to and including today's month, oldest first."""
    return [*previous_months(today, count - 1), (today.year, today.month)]


def spending_trend(expenses: list[Expense], months: list[tuple[int, int]]) -> list[dict[str, Any]]:
    """Total and count for each of `months`, including months with no expenses."""
    totals = {(y, m): [Decimal("0"), 0] for y, m in months}
    for e in expenses:
        bucket = totals.get((e.date.year, e.date.month))
        if bucket:
            bucket[0] += e.amount
            bucket[1] += 1
    return [
        {"month": f"{y}-{m:02d}", "total": float(t), "count": n}
        for (y, m), (t, n) in totals.items()
    ]


def daily_totals(expenses: list[Expense]) -> list[dict[str, Any]]:
    days: dict[dt.date, Decimal] = defaultdict(Decimal)
    for e in expenses:
        days[e.date] += e.amount
    return [{"date": d.isoformat(), "total": float(t)} for d, t in sorted(days.items())]


def monthly_totals(expenses: list[Expense]) -> list[dict[str, Any]]:
    months: dict[str, Decimal] = defaultdict(Decimal)
    for e in expenses:
        months[e.date.strftime("%Y-%m")] += e.amount
    return [{"month": m, "total": float(t)} for m, t in sorted(months.items())]


def unusual_expenses(
    expenses: list[Expense], factor: int = 3, min_history: int = 3
) -> list[dict[str, Any]]:
    """Expenses at least `factor` times the median of their category.

    Categories with fewer than `min_history` records are skipped: there is no baseline yet.
    """
    by_category: dict[str, list[Expense]] = defaultdict(list)
    for e in expenses:
        by_category[e.category.value].append(e)

    flagged = []
    for items in by_category.values():
        if len(items) < min_history:
            continue
        typical = median(e.amount for e in items)
        for e in items:
            if e.amount >= typical * factor:
                flagged.append(
                    {
                        "expense": to_json(e),
                        "category_median": float(typical),
                        "times_median": round(float(e.amount / typical), 1),
                    }
                )
    return sorted(flagged, key=lambda f: f["times_median"], reverse=True)
