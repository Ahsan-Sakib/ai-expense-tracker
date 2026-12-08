"""Create (or validate) the expense spreadsheet.

cd mcp_server && .venv/bin/python -m expense_mcp.spreadsheet
"""

import sys

from expense_mcp.spreadsheet import repository_from_settings
from expense_mcp.spreadsheet.errors import ExpenseError


def main() -> int:
    repo = repository_from_settings()
    try:
        created = repo.initialize()
        result = repo.scan()
    except ExpenseError as e:
        print(f"error: {e.message}", file=sys.stderr)
        return 1
    print(f"{'Created' if created else 'Found'} {repo.path}")
    print(f"{len(result.expenses)} expense(s), {len(result.invalid_rows)} malformed row(s)")
    for bad in result.invalid_rows:
        print(f"  row {bad.row} ({bad.expense_id}): {'; '.join(bad.errors)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
