"""Shared fixtures. Tests only ever use temporary spreadsheets."""

import datetime as dt
from pathlib import Path

import pytest

from expense_mcp.config import DEFAULT_EXPENSES_FILE, get_settings
from expense_mcp.spreadsheet import ExpenseRepository

DHAKA = dt.timezone(dt.timedelta(hours=6))
FIXED_NOW = dt.datetime(2026, 12, 8, 12, 0, tzinfo=DHAKA)


class FakeClock:
    """Deterministic clock; call .advance() to move time forward."""

    def __init__(self, now: dt.datetime = FIXED_NOW) -> None:
        self.now = now

    def __call__(self) -> dt.datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += dt.timedelta(**kwargs)


@pytest.fixture(autouse=True)
def _never_touch_real_data(monkeypatch, tmp_path):
    """Point any settings-based code at a temp file and verify the real file is untouched."""
    before = DEFAULT_EXPENSES_FILE.stat().st_mtime_ns if DEFAULT_EXPENSES_FILE.exists() else None
    monkeypatch.setenv("EXPENSES_FILE", str(tmp_path / "settings-expenses.xlsx"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    after = DEFAULT_EXPENSES_FILE.stat().st_mtime_ns if DEFAULT_EXPENSES_FILE.exists() else None
    assert before == after, "a test modified the real data/expenses.xlsx"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def xlsx_path(tmp_path: Path) -> Path:
    return tmp_path / "expenses.xlsx"


@pytest.fixture
def repo(xlsx_path: Path, clock: FakeClock) -> ExpenseRepository:
    return ExpenseRepository(xlsx_path, lock_timeout=2, clock=clock)


def expense_data(**overrides):
    data = {
        "date": "2026-12-08",
        "amount": 500,
        "category": "Food",
        "description": "Lunch",
        "payment_method": "Cash",
    }
    data.update(overrides)
    return data
