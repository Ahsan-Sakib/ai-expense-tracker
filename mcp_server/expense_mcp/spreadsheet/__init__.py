"""XLSX repository with validation, file locking and backups."""

from expense_mcp.config import Settings, get_settings
from expense_mcp.spreadsheet.repository import COLUMNS, SHEET_NAME, ExpenseRepository


def repository_from_settings(settings: Settings | None = None) -> ExpenseRepository:
    s = settings or get_settings()
    return ExpenseRepository(
        s.expenses_file,
        lock_timeout=s.lock_timeout_seconds,
        backup_dir=s.backup_dir,
        max_backups=s.max_backups,
    )


__all__ = ["COLUMNS", "SHEET_NAME", "ExpenseRepository", "repository_from_settings"]
