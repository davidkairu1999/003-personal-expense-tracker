"""Validation examples use decimal text and synthetic values only."""

import pytest

from expense_tracker.models import (
    ValidationError,
    format_money,
    month_bounds,
    normalize_category,
    parse_amount,
    parse_id,
    validate_date,
    validate_note,
)


@pytest.mark.parametrize(
    ("text", "cents"),
    [("0.01", 1), ("12.50", 1250), ("45", 4500), ("999999999.99", 99999999999)],
)
def test_valid_amounts(text, cents):
    assert parse_amount(text) == cents


@pytest.mark.parametrize(
    "text",
    [
        "-1",
        "0",
        "0.00",
        "abc",
        "",
        "NaN",
        "Infinity",
        "-Infinity",
        "1.001",
        "0.009",
        "1000000000.00",
        "1e999999",
        "1e-999999",
        "$2.00",
    ],
)
def test_invalid_amounts(text):
    with pytest.raises(ValidationError):
        parse_amount(text)


def test_money_arithmetic_and_formatting_are_exact():
    cents = parse_amount("0.10") + parse_amount("0.20")
    assert cents == 30
    assert format_money(cents) == "$0.30"
    assert format_money(0) == "$0.00"
    assert format_money(1250) == "$12.50"


@pytest.mark.parametrize(
    "category",
    [
        "groceries",
        "transport",
        "fitness",
        "entertainment",
        "housing",
        "utilities",
        "other",
    ],
)
def test_supported_categories(category):
    assert normalize_category(f"  {category.upper()}  ") == category


@pytest.mark.parametrize(
    "category", ["", "food", "groceries; DROP TABLE expenses", "fitness\nother"]
)
def test_invalid_categories(category):
    with pytest.raises(ValidationError):
        normalize_category(category)


@pytest.mark.parametrize(
    "text", ["2024-02-29", "2000-02-29", "2026-11-30", "0001-01-01", "9999-12-31"]
)
def test_valid_dates(text):
    assert validate_date(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "2023-02-29",
        "1900-02-29",
        "2026-04-31",
        "2026-13-01",
        "2026-00-10",
        "2026-01-00",
        "2026-1-01",
        "20260101",
        "2026-01-01T00:00:00",
        " 2026-01-01",
        "0000-01-01",
    ],
)
def test_invalid_dates(text):
    with pytest.raises(ValidationError):
        validate_date(text)


@pytest.mark.parametrize(
    ("month", "bounds"),
    [
        ("2024-02", ("2024-02-01", "2024-03-01")),
        ("2026-12", ("2026-12-01", "2027-01-01")),
        ("0001-01", ("0001-01-01", "0001-02-01")),
    ],
)
def test_month_boundaries(month, bounds):
    assert month_bounds(month) == bounds


@pytest.mark.parametrize(
    "month", ["2026-1", "2026-00", "2026-13", "2026-01-01", "0000-01", "abc", ""]
)
def test_invalid_months(month):
    with pytest.raises(ValidationError):
        month_bounds(month)


@pytest.mark.parametrize("value", ["1", 1, "9223372036854775807"])
def test_positive_ids(value):
    assert parse_id(value) == int(value)


@pytest.mark.parametrize(
    "value", ["0", 0, "-1", "1.0", "1 OR 1=1", "", "9223372036854775808"]
)
def test_invalid_ids(value):
    with pytest.raises(ValidationError):
        parse_id(value)


def test_notes_allow_plain_unicode_and_boundary_length():
    assert validate_note("Lunch — café 🍎") == "Lunch — café 🍎"
    assert validate_note("") == ""
    assert validate_note("x" * 500) == "x" * 500


@pytest.mark.parametrize(
    "note",
    [
        "x" * 501,
        "line\nline",
        "tab\there",
        "\x1b[31mred",
        "nul\x00",
        "delete\x7f",
        "format\u202e",
        "invisible\u200b",
    ],
)
def test_unsafe_notes(note):
    with pytest.raises(ValidationError):
        validate_note(note)


def test_money_parsing_is_independent_of_callers_decimal_context():
    from decimal import localcontext

    with localcontext() as context:
        context.prec = 2
        assert parse_amount("12.50") == 1250
        assert parse_amount("999999999.99") == 99999999999
