# Project 003/100 — Personal Expense Tracker

Mission date: 2026-12-01. This structured record is intended for the Google Docs
roadmap, individual project record, and résumé evidence bank.

## Release status

Implementation is undergoing final verification and publication. GitHub, portfolio,
and index evidence will be recorded after their actual checks finish. Personal
learning is pending; the project is not Completed.

## Delivered scope

An installable standard-library Python CLI with an explicit SQLite database path,
USD integer-cent amounts, stable non-reused committed IDs, validated input,
add/list/edit/delete commands, month/category filters, and SQL count/sum/category
summaries. Console command: `expense`; module: `python -m expense_tracker`.

## Learning handoff

Review [architecture.md](architecture.md), [learning-guide.md](learning-guide.md),
[verification.md](verification.md), and [demo.txt](demo.txt). Documentation review,
personal code walkthrough, and independent change remain false/pending.

Reserved challenge: add `summary --by-day`, using SQL `GROUP BY expense_date`,
optional month filtering, chronological output, exact integer cents, empty output,
unchanged default summary behavior, and focused tests. This feature is not
implemented by the initial mission.
