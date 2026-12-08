import datetime as dt
from decimal import Decimal

import pytest

from expense_mcp import analytics
from expense_mcp.spreadsheet.errors import InvalidExpenseError
from expense_mcp.spreadsheet.models import Expense

NOW = dt.datetime(2026, 12, 8, 12, 0, tzinfo=dt.UTC)


def make(n: int, amount, category="Food", date="2026-12-01") -> Expense:
    return Expense(
        expense_id=f"EXP-{n:03d}",
        date=date,
        amount=amount,
        currency="BDT",
        category=category,
        description=f"item {n}",
        payment_method="Cash",
        created_at=NOW,
        updated_at=NOW,
    )


def test_summarize_empty():
    s = analytics.summarize([])
    assert (s["total"], s["count"], s["average"], s["highest"], s["categories"]) == (
        0.0,
        0,
        0.0,
        None,
        [],
    )


def test_summarize_values():
    items = [make(1, 100), make(2, 200, "Transport"), make(3, "50.50")]
    s = analytics.summarize(items, dt.date(2026, 12, 1), dt.date(2026, 12, 31))
    assert s["total"] == 350.5
    assert s["count"] == 3
    assert s["average"] == 116.83
    assert s["highest"]["expense_id"] == "EXP-002"
    assert s["start_date"] == "2026-12-01"


def test_category_breakdown_sorted_with_percentages():
    rows = analytics.category_breakdown([make(1, 300), make(2, 100, "Bills"), make(3, 600)])
    assert rows == [
        {"category": "Food", "total": 900.0, "count": 2, "percentage": 90.0},
        {"category": "Bills", "total": 100.0, "count": 1, "percentage": 10.0},
    ]


def test_total_is_exact():
    assert analytics.total([make(1, "0.10"), make(2, "0.20")]) == Decimal("0.30")


def test_month_range_handles_leap_years():
    assert analytics.month_range(2028, 2) == (dt.date(2028, 2, 1), dt.date(2028, 2, 29))
    assert analytics.month_range(2026, 12)[1] == dt.date(2026, 12, 31)


@pytest.mark.parametrize(("year", "month"), [(2026, 0), (2026, 13), (1999, 5)])
def test_month_range_rejects_invalid(year, month):
    with pytest.raises(InvalidExpenseError):
        analytics.month_range(year, month)


def test_previous_months_cross_year():
    assert analytics.previous_months(dt.date(2026, 2, 10), 3) == [(2025, 11), (2025, 12), (2026, 1)]


def test_daily_and_monthly_totals():
    items = [make(1, 10, date="2026-11-30"), make(2, 5), make(3, 7)]
    assert analytics.daily_totals(items) == [
        {"date": "2026-11-30", "total": 10.0},
        {"date": "2026-12-01", "total": 12.0},
    ]
    assert analytics.monthly_totals(items) == [
        {"month": "2026-11", "total": 10.0},
        {"month": "2026-12", "total": 12.0},
    ]


def test_unusual_expenses_flags_large_amounts_in_known_categories():
    food = [make(i, 100) for i in range(1, 5)] + [make(5, 450)]
    bills = [make(6, 5000, "Bills")]  # one record only: no baseline, not flagged
    flagged = analytics.unusual_expenses(food + bills)
    assert [f["expense"]["expense_id"] for f in flagged] == ["EXP-005"]
    assert flagged[0]["category_median"] == 100.0
    assert flagged[0]["times_median"] == 4.5


def test_last_months_crosses_the_year():
    assert analytics.last_months(dt.date(2026, 2, 15), 4) == [
        (2025, 11),
        (2025, 12),
        (2026, 1),
        (2026, 2),
    ]
    assert analytics.last_months(dt.date(2026, 2, 15), 1) == [(2026, 2)]


def test_spending_trend_fills_empty_months():
    items = [
        make(1, 100, date="2026-10-05"),
        make(2, 50, date="2026-12-01"),
        make(3, 25, date="2026-12-08"),
    ]
    months = [(2026, 10), (2026, 11), (2026, 12)]
    assert analytics.spending_trend(items, months) == [
        {"month": "2026-10", "total": 100.0, "count": 1},
        {"month": "2026-11", "total": 0.0, "count": 0},
        {"month": "2026-12", "total": 75.0, "count": 2},
    ]
