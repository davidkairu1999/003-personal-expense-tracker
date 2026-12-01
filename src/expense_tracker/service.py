"""Expense operations with validation before storage and visible parameterized SQL."""

from datetime import UTC, datetime
from pathlib import Path

from expense_tracker.database import open_database, transaction
from expense_tracker.models import (
    Expense,
    Summary,
    ValidationError,
    month_bounds,
    normalize_category,
    parse_amount,
    parse_id,
    validate_date,
    validate_note,
)


class ExpenseService:
    def __init__(self, path: str | Path):
        self.path = path

    def add(
        self, amount: str, category: str, expense_date: str, note: str = ""
    ) -> Expense:
        cents = parse_amount(amount)
        category = normalize_category(category)
        expense_date = validate_date(expense_date)
        note = validate_note(note)
        created_at = datetime.now(UTC).isoformat(timespec="microseconds")
        with open_database(self.path, write=True) as connection:
            with transaction(connection):
                cursor = connection.execute(
                    "INSERT INTO expenses "
                    "(amount_cents, category, expense_date, note, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (cents, category, expense_date, note, created_at),
                )
                row = connection.execute(
                    "SELECT * FROM expenses WHERE id = ?", (cursor.lastrowid,)
                ).fetchone()
            return Expense(**dict(row))

    def list(
        self, month: str | None = None, category: str | None = None
    ) -> list[Expense]:
        where, parameters = _filters(month, category)
        with open_database(self.path) as connection:
            rows = connection.execute(
                "SELECT * FROM expenses"
                + where
                + " ORDER BY expense_date DESC, id DESC",
                parameters,
            ).fetchall()
            return [Expense(**dict(row)) for row in rows]

    def edit(
        self,
        expense_id: str | int,
        *,
        amount: str | None = None,
        category: str | None = None,
        expense_date: str | None = None,
        note: str | None = None,
    ) -> Expense:
        identifier = parse_id(expense_id)
        changes = {}
        # Only these fixed column names can become executable SQL fragments.
        if amount is not None:
            changes["amount_cents"] = parse_amount(amount)
        if category is not None:
            changes["category"] = normalize_category(category)
        if expense_date is not None:
            changes["expense_date"] = validate_date(expense_date)
        if note is not None:
            changes["note"] = validate_note(note)
        if not changes:
            raise ValidationError("edit requires at least one field to change")
        assignments = ", ".join(column + " = ?" for column in changes)
        with open_database(self.path, write=True) as connection:
            with transaction(connection):
                cursor = connection.execute(
                    "UPDATE expenses SET " + assignments + " WHERE id = ?",
                    (*changes.values(), identifier),
                )
                if cursor.rowcount != 1:
                    raise ValidationError(f"expense ID {identifier} does not exist")
                row = connection.execute(
                    "SELECT * FROM expenses WHERE id = ?", (identifier,)
                ).fetchone()
            return Expense(**dict(row))

    def delete(self, expense_id: str | int, *, confirmed: bool = False) -> None:
        identifier = parse_id(expense_id)
        if not confirmed:
            raise ValidationError("delete requires explicit --yes confirmation")
        with open_database(self.path, write=True) as connection:
            with transaction(connection):
                cursor = connection.execute(
                    "DELETE FROM expenses WHERE id = ?", (identifier,)
                )
                if cursor.rowcount != 1:
                    raise ValidationError(f"expense ID {identifier} does not exist")

    def summary(self, month: str | None = None) -> Summary:
        where, parameters = _filters(month, None)
        with open_database(self.path) as connection:
            # Both reads use one snapshot, even if another process commits.
            with transaction(connection, write=False):
                totals = connection.execute(
                    "SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM expenses"
                    + where,
                    parameters,
                ).fetchone()
                rows = connection.execute(
                    "SELECT category, SUM(amount_cents) FROM expenses"
                    + where
                    + " GROUP BY category ORDER BY category",
                    parameters,
                ).fetchall()
            return Summary(totals[0], totals[1], dict(rows))


def _filters(month: str | None, category: str | None) -> tuple[str, list]:
    clauses = []
    parameters = []
    if month is not None:
        start, end = month_bounds(month)
        clauses.append("expense_date >= ? AND expense_date < ?")
        parameters.extend((start, end))
    if category is not None:
        clauses.append("category = ?")
        parameters.append(normalize_category(category))
    return (" WHERE " + " AND ".join(clauses) if clauses else "", parameters)
