"""XLSX expense repository: the only code in the project that opens the spreadsheet.

Guarantees
----------
* Records are addressed by ``expense_id`` (never by row number). IDs are never reused: the
  next number is kept in a workbook custom property and also checked against existing rows.
* Every write holds an inter-process file lock and is saved atomically (temporary file in the
  same folder + ``os.replace``), so readers never see a half-written workbook and a crash
  cannot truncate the real file.
* A timestamped backup is taken before every update or delete.
* Rows are edited in place, so other rows, extra sheets and the user's formatting survive.
  Malformed rows (e.g. after a manual edit in Excel) are reported, never rewritten or dropped.
* An existing file that is not a valid expense workbook is never overwritten.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import logging
import os
import shutil
import tempfile
import zipfile
from collections.abc import Callable, Iterator, Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

from filelock import FileLock, Timeout
from openpyxl import Workbook, load_workbook
from openpyxl.packaging.custom import IntProperty
from openpyxl.styles import Font, PatternFill
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.worksheet import Worksheet
from pydantic import BaseModel, ValidationError

from expense_mcp.spreadsheet.errors import (
    CorruptRecordError,
    DuplicateExpenseIdError,
    ExpenseNotFoundError,
    InvalidExpenseError,
    SpreadsheetFormatError,
    SpreadsheetLockError,
)
from expense_mcp.spreadsheet.models import (
    ID_PREFIX,
    ID_RE,
    Expense,
    ExpenseCreate,
    ExpenseFilter,
    ExpenseSearch,
    ExpenseUpdate,
    InvalidRow,
    ScanResult,
    validation_details,
)

log = logging.getLogger(__name__)

SHEET_NAME = "Expenses"
COLUMNS: tuple[str, ...] = (
    "expense_id",
    "date",
    "amount",
    "currency",
    "category",
    "description",
    "payment_method",
    "created_at",
    "updated_at",
)
_COL = {name: i + 1 for i, name in enumerate(COLUMNS)}  # 1-based column numbers
_WIDTHS = (12, 12, 12, 10, 15, 40, 16, 27, 27)
NEXT_ID_PROPERTY = "expense_next_id"
DATE_FORMAT = "yyyy-mm-dd"
AMOUNT_FORMAT = "#,##0.00"

Clock = Callable[[], dt.datetime]


def _local_now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def _validate(model: type[BaseModel], data: Any) -> Any:
    if isinstance(data, model):
        return data
    try:
        return model.model_validate(data)
    except ValidationError as e:
        raise InvalidExpenseError("Invalid arguments", details=validation_details(e)) from None


class ExpenseRepository:
    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        lock_timeout: float = 10.0,
        backup_dir: str | os.PathLike[str] | None = None,
        max_backups: int = 50,
        clock: Clock = _local_now,
    ) -> None:
        self.path = Path(path)
        self.lock_path = self.path.with_name(self.path.name + ".lock")
        self.backup_dir = Path(backup_dir) if backup_dir else self.path.parent / "backups"
        self.max_backups = max_backups
        self._clock = clock
        self._lock = FileLock(self.lock_path, timeout=lock_timeout)
        self._cache: tuple[tuple[int, int, int], ScanResult] | None = None

    # ------------------------------------------------------------------ public API: writes

    def initialize(self) -> bool:
        """Create an empty workbook if none exists. Returns True when a file was created."""
        with self._locked():
            if self.path.exists():
                self._load(read_only=True).close()  # validates the existing file
                return False
            self._save(self._new_workbook())
            log.info("Created expense spreadsheet at %s", self.path)
            return True

    def add(self, data: ExpenseCreate | Mapping[str, Any]) -> Expense:
        new = _validate(ExpenseCreate, data)
        self._reject_future(new.date)
        with self._locked():
            wb = self._load_or_create()
            ws = wb[SHEET_NAME]
            now = self._now()
            expense = Expense(
                expense_id=self._allocate_id(wb, ws),
                **new.model_dump(),
                created_at=now,
                updated_at=now,
            )
            self._write_row(ws, self._first_free_row(ws), expense)
            self._save(wb)
        log.info("Added %s (%s BDT, %s)", expense.expense_id, expense.amount, expense.category)
        return expense

    def update(self, expense_id: str, changes: ExpenseUpdate | Mapping[str, Any]) -> Expense:
        expense_id = self._check_id(expense_id)
        upd = _validate(ExpenseUpdate, changes)
        if "date" in upd.model_fields_set:
            self._reject_future(upd.date)
        with self._locked():
            wb = self._load()
            ws = wb[SHEET_NAME]
            row = self._find_row(ws, expense_id)
            current = self._parse_row_or_raise(ws, row)
            merged = current.model_dump() | upd.changes() | {"updated_at": self._now()}
            updated = _validate(Expense, merged)
            self._backup("update", expense_id)
            self._write_row(ws, row, updated)
            self._save(wb)
        log.info("Updated %s: %s", expense_id, sorted(upd.model_fields_set))
        return updated

    def delete(self, expense_id: str) -> Expense:
        """Delete one expense and return what was deleted. Confirmation is the caller's job."""
        expense_id = self._check_id(expense_id)
        with self._locked():
            wb = self._load()
            ws = wb[SHEET_NAME]
            row = self._find_row(ws, expense_id)
            deleted = self._parse_row_or_raise(ws, row)
            self._backup("delete", expense_id)
            ws.delete_rows(row)
            self._save(wb)
        log.info("Deleted %s", expense_id)
        return deleted

    # ------------------------------------------------------------------ public API: reads

    def get(self, expense_id: str) -> Expense:
        expense_id = self._check_id(expense_id)
        matches = [e for e in self.scan().expenses if e.expense_id == expense_id]
        if not matches:
            raise ExpenseNotFoundError(f"No expense with id {expense_id}")
        if len(matches) > 1:
            raise DuplicateExpenseIdError(f"{expense_id} appears on more than one row")
        return matches[0]

    def list_expenses(
        self, criteria: ExpenseFilter | Mapping[str, Any] | None = None
    ) -> list[Expense]:
        """Matching expenses, newest first (by date, then creation time)."""
        f = _validate(ExpenseFilter, criteria or {})
        return self._matching(f)[: f.limit]

    def find(
        self,
        start_date: Any = None,
        end_date: Any = None,
        category: Any = None,
    ) -> list[Expense]:
        """Like list_expenses but without a limit (used for totals and summaries)."""
        f = _validate(
            ExpenseFilter, {"start_date": start_date, "end_date": end_date, "category": category}
        )
        return self._matching(f)

    def _matching(self, f: ExpenseFilter) -> list[Expense]:
        return [
            e
            for e in self.all_expenses()
            if f.contains(e.date) and (f.category is None or e.category == f.category)
        ]

    def search(self, criteria: ExpenseSearch | Mapping[str, Any]) -> list[Expense]:
        """Case-insensitive match: every word of the query must appear in the description,
        category, payment method, ID or ISO date. Newest first."""
        s = _validate(ExpenseSearch, criteria)
        terms = s.query.casefold().split()

        def haystack(e: Expense) -> str:
            parts = (e.description, e.category, e.payment_method, e.expense_id, e.date.isoformat())
            return " ".join(parts).casefold()

        rows = [
            e
            for e in self.all_expenses()
            if s.contains(e.date) and all(t in haystack(e) for t in terms)
        ]
        return rows[: s.limit]

    def all_expenses(self) -> list[Expense]:
        """All valid expenses, newest first."""
        expenses = self.scan().expenses
        return sorted(expenses, key=lambda e: (e.date, e.created_at, e.expense_id), reverse=True)

    def scan(self) -> ScanResult:
        """Read every data row. Never raises for bad rows: they are reported in invalid_rows.

        The result is cached until the file changes. Every save replaces the file, and an edit in
        Excel changes its modification time, so either one makes the next scan read it again.
        """
        try:
            st = self.path.stat()
        except FileNotFoundError:
            return ScanResult()
        key = (st.st_ino, st.st_mtime_ns, st.st_size)
        if self._cache is None or self._cache[0] != key:
            self._cache = (key, self._read_all())
        cached = self._cache[1]
        return ScanResult(list(cached.expenses), list(cached.invalid_rows))

    def _read_all(self) -> ScanResult:
        wb = self._load(read_only=True)
        try:
            ws = wb[SHEET_NAME]
            expenses: list[Expense] = []
            invalid: list[InvalidRow] = []
            for row_no, values in self._data_rows(ws):
                try:
                    expenses.append(self._parse_values(values))
                except ValidationError as e:
                    errors = [f"{d['field']}: {d['message']}" for d in validation_details(e)]
                    raw_id = values[0] if isinstance(values[0], str) else None
                    invalid.append(InvalidRow(row=row_no, expense_id=raw_id, errors=errors))
            if invalid:
                log.warning("%d malformed row(s) in %s were skipped", len(invalid), self.path)
            return ScanResult(expenses=expenses, invalid_rows=invalid)
        finally:
            wb.close()

    # ------------------------------------------------------------------ locking and file I/O

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self._lock:
                yield
        except Timeout:
            raise SpreadsheetLockError(
                "The expense spreadsheet is busy (another write is in progress). Try again."
            ) from None

    def _load(self, *, read_only: bool = False) -> Workbook:
        if not self.path.exists():
            raise ExpenseNotFoundError("The expense spreadsheet is empty")
        try:
            wb = load_workbook(self.path, read_only=read_only)
        except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
            raise SpreadsheetFormatError(
                f"{self.path.name} is not a readable XLSX file: {e}"
            ) from e
        try:
            self._check_layout(wb)
        except SpreadsheetFormatError:
            wb.close()
            raise
        return wb

    def _load_or_create(self) -> Workbook:
        return self._load() if self.path.exists() else self._new_workbook()

    def _save(self, wb: Workbook) -> None:
        fd, tmp = tempfile.mkstemp(
            prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent
        )
        os.close(fd)
        try:
            wb.save(tmp)
            os.replace(tmp, self.path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp)
            raise

    def _backup(self, operation: str, expense_id: str) -> Path:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")
        target = self.backup_dir / f"{self.path.stem}-{stamp}-{operation}-{expense_id}.xlsx"
        shutil.copy2(self.path, target)
        backups = sorted(self.backup_dir.glob(f"{self.path.stem}-*.xlsx"))
        for old in backups[: max(0, len(backups) - self.max_backups)]:
            old.unlink(missing_ok=True)
        return target

    # ------------------------------------------------------------------ workbook layout

    @staticmethod
    def _new_workbook() -> Workbook:
        wb = Workbook()
        ws = wb.active
        ws.title = SHEET_NAME
        ws.append(list(COLUMNS))
        header_fill = PatternFill("solid", fgColor="1B7F5A")
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
        for i, width in enumerate(_WIDTHS):
            ws.column_dimensions[chr(ord("A") + i)].width = width
        ws.freeze_panes = "A2"
        wb.custom_doc_props.append(IntProperty(name=NEXT_ID_PROPERTY, value=1))
        return wb

    @staticmethod
    def _check_layout(wb: Workbook) -> None:
        if SHEET_NAME not in wb.sheetnames:
            raise SpreadsheetFormatError(f"Worksheet '{SHEET_NAME}' is missing")
        ws = wb[SHEET_NAME]
        header = next(
            ws.iter_rows(min_row=1, max_row=1, max_col=len(COLUMNS), values_only=True), ()
        )
        found = tuple(str(v).strip() if v is not None else "" for v in header)
        if found != COLUMNS:
            raise SpreadsheetFormatError(
                "Unexpected header row", details={"expected": list(COLUMNS), "found": list(found)}
            )

    @staticmethod
    def _data_rows(ws: Worksheet) -> Iterator[tuple[int, tuple[Any, ...]]]:
        for row_no, values in enumerate(
            ws.iter_rows(min_row=2, max_col=len(COLUMNS), values_only=True), start=2
        ):
            values = tuple(values) + (None,) * (len(COLUMNS) - len(values))
            if all(v is None or (isinstance(v, str) and not v.strip()) for v in values):
                continue  # blank row
            yield row_no, values

    @staticmethod
    def _parse_values(values: tuple[Any, ...]) -> Expense:
        values = tuple(values)[: len(COLUMNS)]
        values += (None,) * (len(COLUMNS) - len(values))
        data = dict(zip(COLUMNS, values, strict=True))
        if isinstance(data["date"], dt.datetime):  # Excel date cells come back as datetime
            data["date"] = data["date"].date()
        if isinstance(data["amount"], float):
            data["amount"] = Decimal(repr(data["amount"]))
        return Expense.model_validate(data)

    def _parse_row_or_raise(self, ws: Worksheet, row: int) -> Expense:
        values = tuple(c.value for c in ws[row][: len(COLUMNS)])
        try:
            return self._parse_values(values)
        except ValidationError as e:
            raise CorruptRecordError(
                f"Row {row} for {values[0]} has malformed values; fix it in the spreadsheet first",
                details=validation_details(e),
            ) from None

    @staticmethod
    def _write_row(ws: Worksheet, row: int, e: Expense) -> None:
        values = {
            "expense_id": e.expense_id,
            "date": e.date,
            "amount": float(e.amount),
            "currency": e.currency,
            "category": e.category.value,
            "description": e.description,
            "payment_method": e.payment_method.value,
            "created_at": e.created_at.isoformat(timespec="seconds"),
            "updated_at": e.updated_at.isoformat(timespec="seconds"),
        }
        for name, value in values.items():
            cell = ws.cell(row=row, column=_COL[name], value=value)
            if isinstance(value, str):
                # openpyxl turns any string starting with "=" into a formula. Force plain text so
                # user-provided descriptions can never become live spreadsheet formulas.
                cell.data_type = "s"
        ws.cell(row=row, column=_COL["date"]).number_format = DATE_FORMAT
        ws.cell(row=row, column=_COL["amount"]).number_format = AMOUNT_FORMAT

    @staticmethod
    def _first_free_row(ws: Worksheet) -> int:
        row = ws.max_row
        while row > 1 and all(c.value in (None, "") for c in ws[row][: len(COLUMNS)]):
            row -= 1
        return row + 1

    # ------------------------------------------------------------------ IDs and lookup

    @staticmethod
    def _check_id(expense_id: Any) -> str:
        if not isinstance(expense_id, str) or not ID_RE.match(expense_id.strip().upper()):
            raise InvalidExpenseError(
                "expense_id must look like EXP-001",
                details=[{"field": "expense_id", "message": "invalid format"}],
            )
        return expense_id.strip().upper()

    @staticmethod
    def _find_row(ws: Worksheet, expense_id: str) -> int:
        rows = [
            row_no
            for row_no, (value,) in enumerate(
                ws.iter_rows(min_row=2, max_col=1, values_only=True), start=2
            )
            if isinstance(value, str) and value.strip().upper() == expense_id
        ]
        if not rows:
            raise ExpenseNotFoundError(f"No expense with id {expense_id}")
        if len(rows) > 1:
            raise DuplicateExpenseIdError(
                f"{expense_id} appears on rows {rows}; fix the spreadsheet before changing it",
                details={"rows": rows},
            )
        return rows[0]

    @staticmethod
    def _allocate_id(wb: Workbook, ws: Worksheet) -> str:
        highest = 0
        for (value,) in ws.iter_rows(min_row=2, max_col=1, values_only=True):
            if isinstance(value, str) and (m := ID_RE.match(value.strip().upper())):
                highest = max(highest, int(m.group(1)))
        props = wb.custom_doc_props
        stored = props[NEXT_ID_PROPERTY].value if NEXT_ID_PROPERTY in props.names else 1
        number = max(int(stored), highest + 1)
        if NEXT_ID_PROPERTY in props.names:
            props[NEXT_ID_PROPERTY].value = number + 1
        else:
            props.append(IntProperty(name=NEXT_ID_PROPERTY, value=number + 1))
        return f"{ID_PREFIX}{number:03d}"

    # ------------------------------------------------------------------ time

    def today(self) -> dt.date:
        return self._now().date()

    def _now(self) -> dt.datetime:
        now = self._clock()
        return (now if now.tzinfo else now.astimezone()).replace(microsecond=0)

    def _reject_future(self, d: dt.date) -> None:
        if d > self._now().date():
            raise InvalidExpenseError(
                "Expense date cannot be in the future",
                details=[{"field": "date", "message": "cannot be in the future"}],
            )
