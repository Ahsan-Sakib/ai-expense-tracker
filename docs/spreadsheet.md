# Expense spreadsheet

Owned exclusively by the MCP server: `mcp_server/expense_mcp/spreadsheet/`.

| File | Contents |
|---|---|
| `models.py` | Pydantic models and validation rules (`ExpenseCreate`, `ExpenseUpdate`, `Expense`, `ExpenseFilter`, `ExpenseSearch`) |
| `repository.py` | `ExpenseRepository`: the only code that opens the XLSX file |
| `errors.py` | Domain errors with stable `code` values for structured MCP responses |
| `__main__.py` | `make init-data`: create or validate the file |

## File layout

`data/expenses.xlsx` (override with `EXPENSES_FILE`), worksheet **`Expenses`**, header in row 1:

| Column | Stored as | Rules |
|---|---|---|
| `expense_id` | text | `EXP-001`, `EXP-002`, … Generated, unique, never reused. |
| `date` | Excel date (`yyyy-mm-dd`) | Input must be ISO `YYYY-MM-DD`, from 2000-01-01, not in the future. |
| `amount` | number (`#,##0.00`) | Greater than 0, at most 100,000,000, at most 2 decimal places. Handled as `Decimal`. |
| `currency` | text | `BDT` only. |
| `category` | text | Food, Transport, Shopping, Bills, Health, Entertainment, Other (input matched without regard to case). |
| `description` | text | 1–200 characters, trimmed, no control characters or line breaks. Always stored as text, never as a formula. |
| `payment_method` | text | Cash, Card, Mobile Banking, Other. Default: Cash. |
| `created_at` | ISO 8601 text with offset | Set on add. |
| `updated_at` | ISO 8601 text with offset | Set on add and on every update. |

The next ID number is stored in the workbook's custom property `expense_next_id`. On each
add, the repository uses whichever is higher: that counter, or the largest ID in the sheet + 1.
So deleting the last record never frees its ID, and rows typed in by hand never collide.

## Safety guarantees

| Concern | How it is handled |
|---|---|
| Concurrent writers | Every write holds `expenses.xlsx.lock` (`filelock`, waits up to `LOCK_TIMEOUT_SECONDS`, then raises `spreadsheet_busy`). |
| Crash or disk error during a save | The workbook is saved to a temporary file in the same folder, then moved into place with `os.replace`. The real file is either the old version or the new one, never half-written. |
| Destructive operations | A copy goes to `data/backups/expenses-<timestamp>-<update or delete>-<id>.xlsx` first. Only the newest `MAX_BACKUPS` copies are kept. |
| Manual edits in Excel | Rows are edited in place, so other rows, extra columns, extra sheets and formatting survive. Malformed rows are skipped when reading, reported by `scan()`, and never rewritten. They can't be updated or deleted (`corrupt_record`) until fixed by hand. |
| Duplicate IDs (manual copy-paste) | `get`/`update`/`delete` raise `duplicate_id` with the row numbers instead of guessing. |
| Foreign or damaged file | A wrong header, a missing `Expenses` sheet, or a file that isn't XLSX raises `spreadsheet_format`. The file is never overwritten. |
| Formula injection | openpyxl turns any string starting with `=` into a formula, so the repository forces text cells to type `s`. |
| Speed of reads | Parsed rows are cached in memory until the file changes (inode, modification time and size). Every save replaces the file and an edit in Excel changes its time, so a stale read is not possible. With 2,000 rows a read takes about 4 ms instead of about 210 ms. |
| Privacy | The file is created with mode `0600`. `data/` is git-ignored. Tests only use temporary files, and a fixture fails any test that modifies the real file. |

## Error codes

| Code | Meaning |
|---|---|
| `invalid_argument` | Validation failed. `details` is `[{"field", "message"}]`. |
| `not_found` | No expense with that ID, or the spreadsheet does not exist yet. |
| `duplicate_id` | The ID is on more than one row. |
| `corrupt_record` | The target row has malformed values. |
| `spreadsheet_format` | The file is not a valid expense workbook. |
| `spreadsheet_busy` | The write lock was not obtained in time. |

## Repository API

```python
repo = ExpenseRepository(path, lock_timeout=10, max_backups=50)
repo.initialize()                                   # -> bool (created?)
repo.add({"date": "2026-12-08", "amount": 500, "category": "Food", "description": "Lunch"})
repo.get("EXP-001")
repo.update("EXP-001", {"amount": 600})             # only the given fields change
repo.delete("EXP-001")                              # -> the deleted Expense
repo.list_expenses({"start_date": ..., "end_date": ..., "category": ..., "limit": 50})
repo.search({"query": "coffee", "start_date": ..., "end_date": ..., "limit": 50})
repo.all_expenses()                                 # newest first
repo.scan()                                         # ScanResult(expenses, invalid_rows)
```

Confirmation before a delete is **not** the repository's job. The backend handles it
(`POST /chat/confirm`) before it ever calls the `delete_expense` MCP tool.
