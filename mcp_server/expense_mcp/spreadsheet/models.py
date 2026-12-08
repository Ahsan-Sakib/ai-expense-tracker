"""Validated expense models. Every value is checked here before it can reach the spreadsheet."""

import datetime as dt
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    ValidationError,
    model_validator,
)

ID_PREFIX = "EXP-"
ID_RE = re.compile(r"^EXP-(\d{3,})$")
MIN_DATE = dt.date(2000, 1, 1)
MAX_AMOUNT = Decimal("100000000")  # 10 crore BDT: anything larger is almost certainly a typo
CENT = Decimal("0.01")
MAX_DESCRIPTION = 200
MAX_LIMIT = 500


class Category(StrEnum):
    FOOD = "Food"
    TRANSPORT = "Transport"
    SHOPPING = "Shopping"
    BILLS = "Bills"
    HEALTH = "Health"
    ENTERTAINMENT = "Entertainment"
    OTHER = "Other"


class PaymentMethod(StrEnum):
    CASH = "Cash"
    CARD = "Card"
    MOBILE_BANKING = "Mobile Banking"
    OTHER = "Other"


# ---------------------------------------------------------------------------
# Field parsers
# ---------------------------------------------------------------------------


def _letters(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.casefold())


def _enum_parser(enum_cls: type[StrEnum]):
    lookup = {_letters(m.value): m for m in enum_cls}
    allowed = ", ".join(m.value for m in enum_cls)

    def parse(v: Any) -> Any:
        if isinstance(v, enum_cls):
            return v
        if isinstance(v, str) and (m := lookup.get(_letters(v))) is not None:
            return m
        raise ValueError(f"must be one of: {allowed}")

    return parse


_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_date(v: Any) -> dt.date:
    if isinstance(v, dt.datetime):
        raise ValueError("must be a date (YYYY-MM-DD), not a timestamp")
    if isinstance(v, dt.date):
        d = v
    elif isinstance(v, str) and _ISO_DATE.match(v.strip()):
        try:
            d = dt.date.fromisoformat(v.strip())
        except ValueError:
            raise ValueError("is not a valid calendar date") from None
    else:
        raise ValueError("must be an ISO date in the form YYYY-MM-DD")
    if d < MIN_DATE:
        raise ValueError(f"must be on or after {MIN_DATE.isoformat()}")
    return d


def _parse_amount(v: Any) -> Decimal:
    if isinstance(v, bool):
        raise ValueError("must be a number")
    if isinstance(v, int | float):
        v = repr(v)
    if isinstance(v, str):
        try:
            v = Decimal(v.strip().replace(",", ""))
        except InvalidOperation:
            raise ValueError("must be a number") from None
    if not isinstance(v, Decimal):
        raise ValueError("must be a number")
    if not v.is_finite():
        raise ValueError("must be a finite number")
    if v <= 0:
        raise ValueError("must be greater than 0")
    if v > MAX_AMOUNT:
        raise ValueError(f"must not exceed {MAX_AMOUNT:,}")
    if v.quantize(CENT) != v:
        raise ValueError("must have at most 2 decimal places")
    return v.quantize(CENT)


def _amount_to_json(v: Decimal) -> float:
    return float(v)


def _parse_currency(v: Any) -> Any:
    if isinstance(v, str) and v.strip().upper() == "BDT":
        return "BDT"
    raise ValueError("only BDT is supported")


def _check_description(v: str) -> str:
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in v):
        raise ValueError("must not contain control characters or line breaks")
    return v


def _parse_id(v: Any) -> Any:
    return v.strip().upper() if isinstance(v, str) else v


ExpenseId = Annotated[
    str, BeforeValidator(_parse_id), StringConstraints(pattern=ID_RE.pattern, max_length=20)
]
ExpenseDate = Annotated[dt.date, BeforeValidator(_parse_date)]
Amount = Annotated[
    Decimal, BeforeValidator(_parse_amount), PlainSerializer(_amount_to_json, when_used="json")
]
Currency = Annotated[Literal["BDT"], BeforeValidator(_parse_currency)]
CategoryField = Annotated[Category, BeforeValidator(_enum_parser(Category))]
PaymentMethodField = Annotated[PaymentMethod, BeforeValidator(_enum_parser(PaymentMethod))]
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_DESCRIPTION),
    AfterValidator(_check_description),
]


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExpenseCreate(_Strict):
    date: ExpenseDate
    amount: Amount
    currency: Currency = "BDT"
    category: CategoryField
    description: Description
    payment_method: PaymentMethodField = PaymentMethod.CASH


class ExpenseUpdate(_Strict):
    """Partial update: only the fields that were explicitly provided change."""

    date: ExpenseDate | None = None
    amount: Amount | None = None
    category: CategoryField | None = None
    description: Description | None = None
    payment_method: PaymentMethodField | None = None

    @model_validator(mode="after")
    def _at_least_one_non_null_field(self) -> "ExpenseUpdate":
        if not self.model_fields_set:
            raise ValueError("provide at least one field to change")
        nulls = sorted(f for f in self.model_fields_set if getattr(self, f) is None)
        if nulls:
            raise ValueError(f"fields cannot be set to null: {', '.join(nulls)}")
        return self

    def changes(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self.model_fields_set}


class Expense(_Strict):
    """A stored expense record (one spreadsheet row)."""

    expense_id: ExpenseId
    date: ExpenseDate
    amount: Amount
    currency: Currency
    category: CategoryField
    description: Description
    payment_method: PaymentMethodField
    created_at: AwareDatetime
    updated_at: AwareDatetime


class _DateRange(_Strict):
    start_date: ExpenseDate | None = None
    end_date: ExpenseDate | None = None
    limit: int = Field(default=50, ge=1, le=MAX_LIMIT)

    @model_validator(mode="after")
    def _ordered(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        return self

    def contains(self, d: dt.date) -> bool:
        return (self.start_date is None or d >= self.start_date) and (
            self.end_date is None or d <= self.end_date
        )


class ExpenseFilter(_DateRange):
    category: CategoryField | None = None


class ExpenseSearch(_DateRange):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


@dataclass(frozen=True)
class InvalidRow:
    row: int
    expense_id: str | None
    errors: list[str]


@dataclass(frozen=True)
class ScanResult:
    """Everything in the sheet: valid expenses plus rows that failed validation."""

    expenses: list[Expense] = field(default_factory=list)
    invalid_rows: list[InvalidRow] = field(default_factory=list)


def validation_details(exc: ValidationError) -> list[dict[str, str]]:
    """Flatten a Pydantic error into [{"field": ..., "message": ...}] for structured output."""
    out = []
    for err in exc.errors(include_url=False, include_input=False):
        loc = ".".join(str(p) for p in err["loc"]) or "arguments"
        msg = err["msg"].removeprefix("Value error, ")
        out.append({"field": loc, "message": msg})
    return out
