"""Immutable records and validation shared by the CLI and service."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

CATEGORIES = (
    "groceries",
    "transport",
    "fitness",
    "entertainment",
    "housing",
    "utilities",
    "other",
)
MAX_AMOUNT_CENTS = 99_999_999_999
MAX_ID = 9_223_372_036_854_775_807
MAX_NOTE_LENGTH = 500


class ValidationError(ValueError):
    """An input cannot be represented safely in the expense ledger."""


@dataclass(frozen=True)
class Expense:
    id: int
    amount_cents: int
    category: str
    expense_date: str
    note: str
    created_at: str


@dataclass(frozen=True)
class Summary:
    count: int
    total_cents: int
    by_category: dict[str, int]


def parse_amount(value: str) -> int:
    """Accept ordinary decimal USD text without rounding or binary floats."""
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{1,9}(?:\.[0-9]{1,2})?", value
    ):
        raise ValidationError(
            "amount must be decimal USD with at most two decimal places"
        )
    with localcontext() as context:
        context.prec = 28
        cents = int(Decimal(value) * 100)
    if not 1 <= cents <= MAX_AMOUNT_CENTS:
        raise ValidationError("amount must be between $0.01 and $999,999,999.99")
    return cents


def format_money(cents: int) -> str:
    """Format integer cents exactly, including totals larger than one expense."""
    return f"${cents // 100}.{cents % 100:02d}"


def normalize_category(value: str) -> str:
    category = value.strip().lower()
    if category not in CATEGORIES:
        raise ValidationError("category must be one of: " + ", ".join(CATEGORIES))
    return category


def validate_date(value: str) -> str:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValidationError("date must use YYYY-MM-DD")
    try:
        date.fromisoformat(value)
    except ValueError as error:
        raise ValidationError("date must be a valid calendar date") from error
    return value


def month_bounds(value: str) -> tuple[str, str]:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
        raise ValidationError("month must use YYYY-MM")
    start = validate_date(value + "-01")
    year, month = int(value[:4]), int(value[5:])
    # This exclusive sentinel sorts after the final supported day, without
    # constructing an out-of-range Python date or a five-digit year.
    if value == "9999-12":
        end = "9999-12-32"
    elif month == 12:
        end = f"{year + 1:04d}-01-01"
    else:
        end = f"{year:04d}-{month + 1:02d}-01"
    return start, end


def parse_id(value: str | int) -> int:
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,19}", str(value)):
        raise ValidationError("ID must be a positive integer")
    identifier = int(value)
    if not 1 <= identifier <= MAX_ID:
        raise ValidationError("ID must be between 1 and 9223372036854775807")
    return identifier


def validate_note(value: str) -> str:
    if len(value) > MAX_NOTE_LENGTH:
        raise ValidationError("note must contain at most 500 characters")
    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs"} for char in value):
        raise ValidationError("note must not contain control or formatting characters")
    return value
