"""Behavior at the application boundary, using isolated SQLite files."""

from datetime import datetime, timedelta

import pytest

from expense_tracker.models import ValidationError
from expense_tracker.service import ExpenseService


@pytest.fixture
def service(tmp_path):
    return ExpenseService(tmp_path / "expenses.db")


def test_create_read_edit_delete_and_persistence(tmp_path):
    path = tmp_path / "expenses.db"
    service = ExpenseService(path)
    first = service.add("12.50", " GROCERIES ", "2026-11-30", "Lunch")
    assert first.id == 1
    assert first.amount_cents == 1250
    assert first.category == "groceries"
    assert first.expense_date == "2026-11-30"
    assert first.note == "Lunch"
    timestamp = datetime.fromisoformat(first.created_at)
    assert timestamp.utcoffset() == timedelta(0)
    assert ExpenseService(path).list() == [first]
    updated = service.edit(
        first.id, amount="15.00", category="fitness", expense_date="2026-12-01", note=""
    )
    assert updated.id == first.id
    assert updated.created_at == first.created_at
    assert (
        updated.amount_cents,
        updated.category,
        updated.expense_date,
        updated.note,
    ) == (1500, "fitness", "2026-12-01", "")
    assert ExpenseService(path).list() == [updated]
    service.delete(first.id, confirmed=True)
    assert ExpenseService(path).list() == []
    second = service.add("1", "other", "2026-12-01")
    assert second.id > first.id


def test_deleted_highest_id_is_never_reused(service):
    first = service.add("1", "other", "2026-11-30")
    second = service.add("2", "other", "2026-11-30")
    service.delete(second.id, confirmed=True)
    third = service.add("3", "other", "2026-11-30")
    assert third.id > second.id > first.id
    assert [row.id for row in service.list()] == [third.id, first.id]


def test_list_order_filters_and_half_open_boundaries(service):
    nov = service.add("1", "groceries", "2026-11-30")
    dec1 = service.add("2", "groceries", "2026-12-01")
    dec2 = service.add("3", "transport", "2026-12-31")
    dec3 = service.add("4", "groceries", "2026-12-31")
    jan = service.add("5", "groceries", "2027-01-01")
    assert [row.id for row in service.list()] == [
        jan.id,
        dec3.id,
        dec2.id,
        dec1.id,
        nov.id,
    ]
    assert [row.id for row in service.list(month="2026-12")] == [
        dec3.id,
        dec2.id,
        dec1.id,
    ]
    assert [row.id for row in service.list(category=" TRANSPORT ")] == [dec2.id]
    assert [row.id for row in service.list(month="2026-12", category="groceries")] == [
        dec3.id,
        dec1.id,
    ]
    assert service.list(month="2025-12") == []


def test_february_leap_day_and_maximum_year_filter(service):
    leap = service.add("1", "other", "2024-02-29")
    service.add("2", "other", "2024-03-01")
    end = service.add("3", "other", "9999-12-31")
    assert service.list(month="2024-02") == [leap]
    assert service.list(month="9999-12") == [end]
    assert service.summary(month="9999-12").total_cents == 300


def test_summary_exact_totals_and_categories(service):
    service.add("0.10", "groceries", "2026-11-01")
    service.add("0.20", "groceries", "2026-11-30")
    service.add("45", "transport", "2026-11-30")
    service.add("12.50", "other", "2026-12-01")
    result = service.summary()
    assert result.count == 4
    assert result.total_cents == 5780
    assert result.by_category == {"groceries": 30, "other": 1250, "transport": 4500}
    november = service.summary(month="2026-11")
    assert november.count == 3
    assert november.total_cents == 4530
    assert november.by_category == {"groceries": 30, "transport": 4500}


def test_empty_summary(service):
    result = service.summary()
    assert result.count == 0
    assert result.total_cents == 0
    assert result.by_category == {}


def test_sql_injection_text_is_stored_as_data(service):
    payload = "'); DROP TABLE expenses; --"
    record = service.add("1", "other", "2026-11-30", payload)
    assert service.list()[0].note == payload
    service.edit(record.id, note="' OR 1=1 --")
    assert service.list()[0].note == "' OR 1=1 --"
    assert service.summary().count == 1


def test_invalid_edit_preserves_entire_record(service):
    before = service.add("12.50", "groceries", "2026-11-30", "Original")
    with pytest.raises(ValidationError):
        service.edit(before.id, amount="15", note="bad\ncontrol")
    assert service.list() == [before]
    with pytest.raises(ValidationError):
        service.edit(before.id)
    assert service.list() == [before]


def test_delete_requires_confirmation(service):
    record = service.add("1", "other", "2026-11-30")
    with pytest.raises(ValidationError):
        service.delete(record.id)
    assert service.list() == [record]


def test_missing_ids_are_errors(service):
    service.add("1", "other", "2026-11-30")
    with pytest.raises(
        ValidationError, match="(?i)(not found|does not exist|no expense)"
    ):
        service.edit(999, amount="2")
    with pytest.raises(
        ValidationError, match="(?i)(not found|does not exist|no expense)"
    ):
        service.delete(999, confirmed=True)


@pytest.mark.parametrize(
    "operation",
    [
        lambda s: s.add("0", "other", "2026-11-30"),
        lambda s: s.add("1", "invalid", "2026-11-30"),
        lambda s: s.add("1", "other", "2026-02-29"),
        lambda s: s.list(month="bad"),
        lambda s: s.list(category="bad"),
        lambda s: s.summary(month="bad"),
        lambda s: s.edit("invalid", amount="2"),
        lambda s: s.delete("invalid", confirmed=True),
    ],
)
def test_invalid_input_does_not_create_database(tmp_path, operation):
    path = tmp_path / "must-not-exist.db"
    with pytest.raises(ValidationError):
        operation(ExpenseService(path))
    assert not path.exists()


def test_summary_uses_sql_aggregates_with_one_read_snapshot(service, monkeypatch):
    from contextlib import contextmanager

    import expense_tracker.service as service_module

    service.add("0.10", "groceries", "2026-11-30")
    service.add("0.20", "groceries", "2026-11-30")
    original_open = service_module.open_database
    statements = []

    @contextmanager
    def traced_open(*args, **kwargs):
        with original_open(*args, **kwargs) as connection:
            connection.set_trace_callback(statements.append)
            yield connection

    monkeypatch.setattr(service_module, "open_database", traced_open)
    result = service.summary(month="2026-11")
    assert result.total_cents == 30
    assert statements[0] == "BEGIN"
    assert statements[-1] == "COMMIT"
    assert any("COUNT(*)" in sql and "SUM(amount_cents)" in sql for sql in statements)
    assert any(
        "SUM(amount_cents)" in sql and "GROUP BY category" in sql for sql in statements
    )
