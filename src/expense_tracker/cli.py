"""Installed ``expense`` and module entry point."""

import argparse
import sys

from expense_tracker import __version__
from expense_tracker.database import DatabaseError
from expense_tracker.models import Expense, ValidationError, format_money
from expense_tracker.service import ExpenseService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Track USD expenses in an explicit SQLite database."
    )
    parser.add_argument("--version", action="version", version=f"expense {__version__}")
    parser.add_argument(
        "--db",
        metavar="PATH",
        help="explicit database path (required for data commands)",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="record an expense")
    add.add_argument("amount")
    add.add_argument("--category", required=True)
    add.add_argument("--date", required=True)
    add.add_argument("--note", default="")
    listing = commands.add_parser("list", help="list matching expenses, newest first")
    listing.add_argument("--month")
    listing.add_argument("--category")
    edit = commands.add_parser("edit", help="edit fields of an expense")
    edit.add_argument("id")
    edit.add_argument("--amount")
    edit.add_argument("--category")
    edit.add_argument("--date")
    edit.add_argument("--note")
    delete = commands.add_parser("delete", help="delete an expense with confirmation")
    delete.add_argument("id")
    delete.add_argument("--yes", action="store_true")
    summary = commands.add_parser("summary", help="show counts and category totals")
    summary.add_argument("--month")
    return parser


def _print_expense(expense: Expense) -> None:
    print(
        f"{expense.id} | {expense.expense_date} | {format_money(expense.amount_cents)}"
        f" | {expense.category} | {expense.note}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.db:
        parser.error("--db PATH is required for every data command")
    if args.command == "delete" and not args.yes:
        parser.error("delete requires --yes confirmation")
    if args.command == "edit" and all(
        value is None for value in (args.amount, args.category, args.date, args.note)
    ):
        parser.error("edit requires at least one field to change")
    service = ExpenseService(args.db)
    try:
        if args.command == "add":
            expense = service.add(args.amount, args.category, args.date, args.note)
            print(f"Added expense {expense.id}.")
            _print_expense(expense)
        elif args.command == "list":
            expenses = service.list(args.month, args.category)
            if not expenses:
                print("No expenses found.")
            else:
                print("ID | Date | Amount (USD) | Category | Note")
                for expense in expenses:
                    _print_expense(expense)
        elif args.command == "edit":
            expense = service.edit(
                args.id,
                amount=args.amount,
                category=args.category,
                expense_date=args.date,
                note=args.note,
            )
            print(f"Updated expense {expense.id}.")
            _print_expense(expense)
        elif args.command == "delete":
            service.delete(args.id, confirmed=args.yes)
            print(f"Deleted expense {int(args.id)}.")
        elif args.command == "summary":
            summary = service.summary(args.month)
            if summary.count == 0:
                print("No expenses found.")
            print(f"Total expenses: {summary.count}")
            print(f"Total spent (USD): {format_money(summary.total_cents)}")
            for category, cents in summary.by_category.items():
                print(f"{category}: {format_money(cents)}")
    except (ValidationError, DatabaseError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0
