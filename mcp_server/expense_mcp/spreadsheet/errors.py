"""Domain errors raised by the spreadsheet repository.

Each error has a stable ``code`` so the MCP layer can return structured, machine-readable
failures instead of stack traces.
"""

from __future__ import annotations

from typing import Any


class ExpenseError(Exception):
    code = "expense_error"

    def __init__(self, message: str, *, details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            out["details"] = self.details
        return out


class InvalidExpenseError(ExpenseError):
    """Arguments failed validation (amount, date, category, ...)."""

    code = "invalid_argument"


class ExpenseNotFoundError(ExpenseError):
    code = "not_found"


class DuplicateExpenseIdError(ExpenseError):
    """The same expense_id appears on more than one row (e.g. after a manual edit)."""

    code = "duplicate_id"


class CorruptRecordError(ExpenseError):
    """The targeted row exists but its stored values are malformed."""

    code = "corrupt_record"


class SpreadsheetFormatError(ExpenseError):
    """The file is not a valid expense workbook. It is never overwritten in that case."""

    code = "spreadsheet_format"


class SpreadsheetLockError(ExpenseError):
    """Another process held the write lock for longer than the timeout."""

    code = "spreadsheet_busy"
