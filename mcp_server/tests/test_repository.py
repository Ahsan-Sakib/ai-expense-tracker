"""Spreadsheet repository: CRUD, validation, empty files, malformed data, locking, backups."""

import datetime as dt
import multiprocessing
import os
import stat
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import expense_data
from filelock import FileLock
from openpyxl import Workbook, load_workbook

from expense_mcp.spreadsheet import COLUMNS, SHEET_NAME, ExpenseRepository
from expense_mcp.spreadsheet.errors import (
    CorruptRecordError,
    DuplicateExpenseIdError,
    ExpenseNotFoundError,
    InvalidExpenseError,
    SpreadsheetFormatError,
    SpreadsheetLockError,
)
from expense_mcp.spreadsheet.models import Category, PaymentMethod


def sheet_rows(path: Path) -> list[tuple]:
    wb = load_workbook(path)
    rows = list(wb[SHEET_NAME].iter_rows(values_only=True))
    wb.close()
    return rows


def write_raw_rows(path: Path, rows: list[list]) -> None:
    """Simulate a user editing the file by hand in Excel."""
    wb = load_workbook(path)
    for r in rows:
        wb[SHEET_NAME].append(r)
    wb.save(path)


# --------------------------------------------------------------------------- creation & empty


class TestInitialize:
    def test_creates_workbook_with_expected_layout(self, repo, xlsx_path):
        assert repo.initialize() is True
        wb = load_workbook(xlsx_path)
        assert wb.sheetnames == [SHEET_NAME]
        assert next(wb[SHEET_NAME].iter_rows(values_only=True)) == COLUMNS
        assert wb[SHEET_NAME].freeze_panes == "A2"

    def test_file_is_private_to_the_user(self, repo, xlsx_path):
        repo.initialize()
        assert stat.S_IMODE(xlsx_path.stat().st_mode) == 0o600

    def test_second_initialize_keeps_existing_data(self, repo):
        repo.initialize()
        repo.add(expense_data())
        assert repo.initialize() is False
        assert len(repo.all_expenses()) == 1

    def test_creates_missing_parent_folder(self, tmp_path, clock):
        repo = ExpenseRepository(tmp_path / "nested" / "dir" / "expenses.xlsx", clock=clock)
        repo.add(expense_data())
        assert repo.path.exists()


class TestEmptySpreadsheet:
    def test_reads_on_missing_file_return_nothing_and_create_nothing(self, repo, xlsx_path):
        assert repo.all_expenses() == []
        assert repo.list_expenses() == []
        assert repo.search({"query": "lunch"}) == []
        assert not xlsx_path.exists()

    def test_header_only_file(self, repo):
        repo.initialize()
        assert repo.all_expenses() == []
        assert repo.scan().invalid_rows == []

    def test_get_update_delete_on_empty(self, repo):
        for op in (
            lambda: repo.get("EXP-001"),
            lambda: repo.update("EXP-001", {"amount": 1}),
            lambda: repo.delete("EXP-001"),
        ):
            with pytest.raises(ExpenseNotFoundError):
                op()
        repo.initialize()
        with pytest.raises(ExpenseNotFoundError):
            repo.delete("EXP-001")

    def test_first_add_creates_file(self, repo, xlsx_path):
        e = repo.add(expense_data())
        assert e.expense_id == "EXP-001"
        assert xlsx_path.exists()


# --------------------------------------------------------------------------- add / get


class TestAdd:
    def test_add_returns_full_record(self, repo, clock):
        e = repo.add(expense_data(amount="99.5", description="  Coffee  "))
        assert e.expense_id == "EXP-001"
        assert e.date == dt.date(2026, 12, 8)
        assert e.amount == Decimal("99.50")
        assert e.currency == "BDT"
        assert e.category is Category.FOOD
        assert e.description == "Coffee"
        assert e.created_at == e.updated_at == clock.now

    def test_ids_are_sequential_and_unique(self, repo):
        ids = [repo.add(expense_data()).expense_id for _ in range(3)]
        assert ids == ["EXP-001", "EXP-002", "EXP-003"]

    def test_values_persist_across_instances(self, repo, xlsx_path, clock):
        added = repo.add(expense_data(amount=1500, category="Bills", description="Electricity"))
        reopened = ExpenseRepository(xlsx_path, clock=clock)
        assert reopened.get(added.expense_id) == added

    def test_stored_cells_have_native_types(self, repo, xlsx_path):
        repo.add(expense_data(amount=1234.5))
        row = sheet_rows(xlsx_path)[1]
        assert row[:7] == (
            "EXP-001",
            dt.datetime(2026, 12, 8),
            1234.5,
            "BDT",
            "Food",
            "Lunch",
            "Cash",
        )
        assert row[7] == "2026-12-08T12:00:00+06:00"

    def test_normalizes_category_payment_method_and_currency(self, repo):
        e = repo.add(
            expense_data(category="transport", payment_method="mobile banking", currency="bdt")
        )
        assert e.category is Category.TRANSPORT
        assert e.payment_method is PaymentMethod.MOBILE_BANKING
        assert e.currency == "BDT"

    def test_payment_method_defaults_to_cash(self, repo):
        data = expense_data()
        del data["payment_method"]
        assert repo.add(data).payment_method is PaymentMethod.CASH

    def test_json_output_uses_numbers_and_iso_strings(self, repo):
        out = repo.add(expense_data(amount=500)).model_dump(mode="json")
        assert out["amount"] == 500.0
        assert out["date"] == "2026-12-08"
        assert out["category"] == "Food"

    def test_formula_like_description_is_stored_as_text(self, repo, xlsx_path):
        evil = '=HYPERLINK("http://evil.example","click")'
        e = repo.add(expense_data(description=evil))
        repo.add(expense_data())  # a second save must keep the first cell as text too
        assert repo.get(e.expense_id).description == evil
        sheet_xml = zipfile.ZipFile(xlsx_path).read("xl/worksheets/sheet1.xml")
        assert b"<f>" not in sheet_xml


class TestGet:
    def test_get_is_case_insensitive_on_id(self, repo):
        repo.add(expense_data())
        assert repo.get(" exp-001 ").expense_id == "EXP-001"

    @pytest.mark.parametrize("bad", ["1", "EXP-1", "row 2", "", None, 5])
    def test_malformed_id_rejected(self, repo, bad):
        with pytest.raises(InvalidExpenseError):
            repo.get(bad)

    def test_unknown_id(self, repo):
        repo.add(expense_data())
        with pytest.raises(ExpenseNotFoundError):
            repo.get("EXP-999")


# --------------------------------------------------------------------------- validation


class TestValidation:
    @pytest.mark.parametrize(
        "amount", [0, -5, "abc", "", 1.234, "1e12", True, float("nan"), float("inf"), None]
    )
    def test_invalid_amount(self, repo, xlsx_path, amount):
        with pytest.raises(InvalidExpenseError) as exc:
            repo.add(expense_data(amount=amount))
        assert exc.value.details[0]["field"] == "amount"
        assert not xlsx_path.exists()

    @pytest.mark.parametrize("amount", ["1,500", "0.01", 100000000, "250.50"])
    def test_valid_amount_forms(self, repo, amount):
        repo.add(expense_data(amount=amount))

    @pytest.mark.parametrize(
        "date",
        [
            "2026-13-01",
            "2026-02-30",
            "08/12/2026",
            "2026-12-08T10:00:00",
            "yesterday",
            20261208,
            "1999-12-31",
            None,
        ],
    )
    def test_invalid_date(self, repo, date):
        with pytest.raises(InvalidExpenseError) as exc:
            repo.add(expense_data(date=date))
        assert exc.value.details[0]["field"] == "date"

    def test_future_date_rejected(self, repo, xlsx_path):
        with pytest.raises(InvalidExpenseError, match="future"):
            repo.add(expense_data(date="2026-12-09"))
        assert not xlsx_path.exists()

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("category", "Groceries"),
            ("payment_method", "Cheque"),
            ("currency", "USD"),
            ("description", "   "),
            ("description", "x" * 201),
            ("description", "line1\nline2"),
        ],
    )
    def test_invalid_fields(self, repo, field, value):
        with pytest.raises(InvalidExpenseError) as exc:
            repo.add(expense_data(**{field: value}))
        assert exc.value.details[0]["field"] == field

    def test_unknown_fields_rejected(self, repo):
        with pytest.raises(InvalidExpenseError):
            repo.add(expense_data(expense_id="EXP-777"))

    def test_error_is_structured(self, repo):
        with pytest.raises(InvalidExpenseError) as exc:
            repo.add(expense_data(amount=-1))
        assert exc.value.to_dict() == {
            "code": "invalid_argument",
            "message": "Invalid arguments",
            "details": [{"field": "amount", "message": "must be greater than 0"}],
        }


# --------------------------------------------------------------------------- update


class TestUpdate:
    def test_only_provided_fields_change(self, repo, clock):
        original = repo.add(expense_data())
        clock.advance(minutes=5)
        updated = repo.update("EXP-001", {"amount": 600})
        assert updated.amount == Decimal("600.00")
        assert updated.model_dump(exclude={"amount", "updated_at"}) == original.model_dump(
            exclude={"amount", "updated_at"}
        )
        assert updated.created_at == original.created_at
        assert updated.updated_at == clock.now
        assert repo.get("EXP-001") == updated

    def test_update_several_fields(self, repo):
        repo.add(expense_data())
        u = repo.update(
            "EXP-001", {"category": "health", "description": "Medicine", "date": "2026-12-07"}
        )
        assert (u.category, u.description, u.date) == (
            Category.HEALTH,
            "Medicine",
            dt.date(2026, 12, 7),
        )

    def test_other_rows_untouched(self, repo):
        a = repo.add(expense_data(description="A"))
        repo.add(expense_data(description="B"))
        c = repo.add(expense_data(description="C"))
        repo.update("EXP-002", {"description": "B2"})
        assert repo.get("EXP-001") == a
        assert repo.get("EXP-003") == c

    @pytest.mark.parametrize(
        "changes",
        [{}, {"amount": None}, {"amount": 0}, {"currency": "USD"}, {"expense_id": "EXP-9"}],
    )
    def test_invalid_updates_change_nothing(self, repo, changes):
        before = repo.add(expense_data())
        with pytest.raises(InvalidExpenseError):
            repo.update("EXP-001", changes)
        assert repo.get("EXP-001") == before

    def test_update_to_future_date_rejected(self, repo):
        repo.add(expense_data())
        with pytest.raises(InvalidExpenseError, match="future"):
            repo.update("EXP-001", {"date": "2027-01-01"})

    def test_update_unknown_id(self, repo):
        repo.add(expense_data())
        with pytest.raises(ExpenseNotFoundError):
            repo.update("EXP-404", {"amount": 1})

    def test_backup_holds_previous_value(self, repo):
        repo.add(expense_data(amount=500))
        repo.update("EXP-001", {"amount": 600})
        backups = list(repo.backup_dir.glob("*-update-EXP-001.xlsx"))
        assert len(backups) == 1
        assert sheet_rows(backups[0])[1][2] == 500


# --------------------------------------------------------------------------- delete


class TestDelete:
    def test_delete_returns_record_and_removes_row(self, repo):
        repo.add(expense_data(description="Lunch"))
        coffee = repo.add(expense_data(description="Coffee", amount=200))
        repo.add(expense_data(description="Dinner"))
        assert repo.delete("EXP-002") == coffee
        assert [e.description for e in repo.all_expenses()] == ["Dinner", "Lunch"]
        with pytest.raises(ExpenseNotFoundError):
            repo.get("EXP-002")

    def test_ids_are_never_reused(self, repo):
        repo.add(expense_data())
        repo.add(expense_data())
        repo.delete("EXP-002")
        assert repo.add(expense_data()).expense_id == "EXP-003"

    def test_backup_taken_before_delete(self, repo):
        repo.add(expense_data())
        repo.delete("EXP-001")
        (backup,) = repo.backup_dir.glob("*-delete-EXP-001.xlsx")
        assert sheet_rows(backup)[1][0] == "EXP-001"
        assert repo.all_expenses() == []

    def test_old_backups_are_pruned(self, xlsx_path, clock):
        repo = ExpenseRepository(xlsx_path, max_backups=2, clock=clock)
        repo.add(expense_data())
        for amount in (1, 2, 3):
            repo.update("EXP-001", {"amount": amount})
        assert len(list(repo.backup_dir.glob("*.xlsx"))) == 2


# --------------------------------------------------------------------------- list / search


@pytest.fixture
def sample(repo, clock):
    rows = [
        ("2026-11-30", 1500, "Bills", "Electricity bill"),
        ("2026-12-01", 200, "Food", "Coffee at office"),
        ("2026-12-05", 120, "Transport", "Rickshaw"),
        ("2026-12-07", 250, "Food", "Coffee with friends"),
        ("2026-12-08", 500, "Food", "Lunch"),
    ]
    for date, amount, category, description in rows:
        repo.add(expense_data(date=date, amount=amount, category=category, description=description))
        clock.advance(minutes=1)
    return repo


class TestListAndSearch:
    def test_newest_first(self, sample):
        assert [e.description for e in sample.list_expenses()][:2] == [
            "Lunch",
            "Coffee with friends",
        ]

    def test_same_day_sorted_by_creation(self, repo, clock):
        repo.add(expense_data(description="first"))
        clock.advance(minutes=1)
        repo.add(expense_data(description="second"))
        assert [e.description for e in repo.list_expenses()] == ["second", "first"]

    def test_filter_by_date_range_inclusive(self, sample):
        got = sample.list_expenses({"start_date": "2026-12-01", "end_date": "2026-12-07"})
        assert [e.date.day for e in got] == [7, 5, 1]

    def test_filter_by_category_and_limit(self, sample):
        assert len(sample.list_expenses({"category": "food"})) == 3
        assert len(sample.list_expenses({"category": "food", "limit": 2})) == 2

    @pytest.mark.parametrize(
        "criteria",
        [
            {"start_date": "2026-12-08", "end_date": "2026-12-01"},
            {"limit": 0},
            {"limit": 501},
            {"category": "Pets"},
        ],
    )
    def test_invalid_filters(self, sample, criteria):
        with pytest.raises(InvalidExpenseError):
            sample.list_expenses(criteria)

    def test_search_returns_every_match_for_ambiguous_query(self, sample):
        got = sample.search({"query": "coffee"})
        assert [e.expense_id for e in got] == ["EXP-004", "EXP-002"]

    def test_search_all_terms_case_insensitive(self, sample):
        assert [e.description for e in sample.search({"query": "COFFEE friends"})] == [
            "Coffee with friends"
        ]

    def test_search_by_category_and_date_range(self, sample):
        got = sample.search({"query": "food", "start_date": "2026-12-06"})
        assert [e.description for e in got] == ["Lunch", "Coffee with friends"]

    def test_search_by_iso_date(self, sample):
        assert [e.description for e in sample.search({"query": "2026-12-05"})] == ["Rickshaw"]

    def test_search_no_match_and_empty_query(self, sample):
        assert sample.search({"query": "pizza"}) == []
        with pytest.raises(InvalidExpenseError):
            sample.search({"query": "  "})


# --------------------------------------------------------------------------- damaged files


class TestMalformedData:
    def test_malformed_rows_reported_and_preserved(self, repo, xlsx_path):
        repo.add(expense_data())
        write_raw_rows(
            xlsx_path,
            [
                ["EXP-050", "not a date", "abc", "BDT", "Food", "typed by hand", "Cash", "x", "y"],
                [None] * 9,  # blank row: ignored silently
            ],
        )
        scan = repo.scan()
        assert [e.expense_id for e in scan.expenses] == ["EXP-001"]
        assert [(r.row, r.expense_id) for r in scan.invalid_rows] == [(3, "EXP-050")]
        assert any(err.startswith("date:") for err in scan.invalid_rows[0].errors)

        added = repo.add(expense_data())  # writes after the bad row, keeps it intact
        assert added.expense_id == "EXP-051"  # and never collides with its ID
        assert sheet_rows(xlsx_path)[2][1] == "not a date"

    def test_corrupt_target_row_cannot_be_changed(self, repo, xlsx_path):
        repo.initialize()
        write_raw_rows(xlsx_path, [["EXP-007", "2026-12-01", -1, "BDT", "Food", "x", "Cash"]])
        with pytest.raises(CorruptRecordError):
            repo.update("EXP-007", {"amount": 5})
        with pytest.raises(CorruptRecordError):
            repo.delete("EXP-007")

    def test_duplicate_ids_are_ambiguous(self, repo, xlsx_path):
        first = repo.add(expense_data())
        row = [first.expense_id, dt.date(2026, 12, 1), 10, "BDT", "Food", "copy", "Cash"]
        row += [first.created_at.isoformat(), first.updated_at.isoformat()]
        write_raw_rows(xlsx_path, [row])
        with pytest.raises(DuplicateExpenseIdError):
            repo.get("EXP-001")
        with pytest.raises(DuplicateExpenseIdError) as exc:
            repo.delete("EXP-001")
        assert exc.value.details == {"rows": [2, 3]}
        assert len(repo.scan().expenses) == 2  # nothing was deleted

    def test_wrong_header_is_refused_and_file_untouched(self, repo, xlsx_path):
        wb = Workbook()
        wb.active.title = SHEET_NAME
        wb.active.append(["id", "when", "how much"])
        wb.save(xlsx_path)
        before = xlsx_path.read_bytes()
        with pytest.raises(SpreadsheetFormatError) as exc:
            repo.add(expense_data())
        assert exc.value.details["found"][:3] == ["id", "when", "how much"]
        with pytest.raises(SpreadsheetFormatError):
            repo.all_expenses()
        assert xlsx_path.read_bytes() == before

    def test_missing_sheet_is_refused(self, repo, xlsx_path):
        wb = Workbook()
        wb.active.title = "Sheet1"
        wb.save(xlsx_path)
        with pytest.raises(SpreadsheetFormatError, match="missing"):
            repo.add(expense_data())

    @pytest.mark.parametrize("content", [b"", b"not a spreadsheet"])
    def test_non_xlsx_file_is_never_overwritten(self, repo, xlsx_path, content):
        xlsx_path.write_bytes(content)
        with pytest.raises(SpreadsheetFormatError):
            repo.add(expense_data())
        with pytest.raises(SpreadsheetFormatError):
            repo.initialize()
        assert xlsx_path.read_bytes() == content

    def test_extra_sheets_and_columns_survive_writes(self, repo, xlsx_path):
        repo.add(expense_data())
        wb = load_workbook(xlsx_path)
        wb.create_sheet("My notes")["A1"] = "keep me"
        wb[SHEET_NAME]["J2"] = "my comment"
        wb.save(xlsx_path)
        repo.add(expense_data())
        repo.update("EXP-001", {"amount": 9})
        wb = load_workbook(xlsx_path)
        assert wb["My notes"]["A1"].value == "keep me"
        assert wb[SHEET_NAME]["J2"].value == "my comment"


# --------------------------------------------------------------------------- locking


def _add_many(path: str, worker: int, count: int) -> list[str]:
    repo = ExpenseRepository(path, lock_timeout=60)
    return [
        repo.add(expense_data(description=f"worker {worker} #{i}", date="2026-01-01")).expense_id
        for i in range(count)
    ]


class TestLocking:
    def test_write_fails_cleanly_while_another_process_holds_the_lock(self, xlsx_path, clock):
        repo = ExpenseRepository(xlsx_path, lock_timeout=0.2, clock=clock)
        repo.add(expense_data())
        before = xlsx_path.read_bytes()
        with FileLock(repo.lock_path):
            with pytest.raises(SpreadsheetLockError) as exc:
                repo.add(expense_data())
            assert exc.value.code == "spreadsheet_busy"
            assert len(repo.all_expenses()) == 1  # reads still work during a write
        assert xlsx_path.read_bytes() == before
        repo.add(expense_data())  # and writes work again once released

    def test_concurrent_processes_never_lose_or_duplicate_records(self, xlsx_path):
        ctx = multiprocessing.get_context("spawn")
        workers, per_worker = 4, 5
        with ctx.Pool(workers) as pool:
            results = pool.starmap(
                _add_many, [(str(xlsx_path), w, per_worker) for w in range(workers)]
            )
        ids = [i for r in results for i in r]
        assert len(ids) == len(set(ids)) == workers * per_worker
        stored = ExpenseRepository(xlsx_path).all_expenses()
        assert sorted(e.expense_id for e in stored) == sorted(ids)

    def test_no_temporary_files_left_behind(self, repo, xlsx_path):
        repo.add(expense_data())
        repo.update("EXP-001", {"amount": 1})
        leftovers = [p.name for p in xlsx_path.parent.iterdir() if p.name.endswith(".tmp")]
        assert leftovers == []

    def test_failed_save_keeps_original_file(self, repo, xlsx_path, monkeypatch):
        repo.add(expense_data())
        before = xlsx_path.read_bytes()

        def boom(*_a, **_k):
            raise OSError("disk full")

        monkeypatch.setattr(os, "replace", boom)
        with pytest.raises(OSError, match="disk full"):
            repo.add(expense_data())
        assert xlsx_path.read_bytes() == before
        assert not [p for p in xlsx_path.parent.iterdir() if p.name.endswith(".tmp")]


# --------------------------------------------------------------------------- read cache


def test_reads_are_cached_until_the_file_changes(repo, xlsx_path, monkeypatch):
    repo.add(expense_data())
    loads = []
    real_read = repo._read_all
    monkeypatch.setattr(repo, "_read_all", lambda: loads.append(1) or real_read())

    repo.all_expenses()
    repo.list_expenses()
    repo.find("2026-12-01")
    assert len(loads) == 1

    repo.add(expense_data(description="Dinner"))
    assert [e.description for e in repo.all_expenses()] == ["Dinner", "Lunch"]
    assert len(loads) == 2


def test_edit_outside_the_repository_is_seen(repo, xlsx_path):
    repo.add(expense_data(description="Lunch"))
    assert repo.get("EXP-001").description == "Lunch"

    wb = load_workbook(xlsx_path)
    wb[SHEET_NAME].cell(row=2, column=COLUMNS.index("description") + 1, value="Edited in Excel")
    wb.save(xlsx_path)

    assert repo.get("EXP-001").description == "Edited in Excel"


def test_write_by_another_repository_is_seen(repo, xlsx_path, clock):
    repo.add(expense_data())
    assert len(repo.all_expenses()) == 1
    other = ExpenseRepository(xlsx_path, lock_timeout=2, clock=clock)
    other.add(expense_data(description="Dinner"))
    assert len(repo.all_expenses()) == 2


def test_cached_lists_cannot_be_changed_by_callers(repo):
    repo.add(expense_data())
    repo.scan().expenses.clear()
    assert len(repo.scan().expenses) == 1
