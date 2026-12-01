# Personal Expense Tracker

Project 003 in the Project 100 curriculum: an installable Python CLI for recording
and summarizing personal expenses in a local SQLite database. It uses only Python
standard-library modules at runtime and stores USD amounts as integer cents.

The implementation and verification evidence are recorded in
[the verification record](docs/verification.md) and
[the consolidated project report](docs/project-report.md). Personal documentation
review, a code walkthrough, and the independent feature challenge remain pending.
Implementation does not mean the learning work is complete.

## Features

- Add, list, edit, and delete expenses using stable integer IDs.
- Filter lists by calendar month, category, or both.
- Summarize the record count, total spending, and category totals with SQL.
- Preserve exact USD arithmetic: `$0.10 + $0.20 = $0.30`.
- Validate dates, categories, amounts, IDs, and notes before storing changes.
- Require an explicit database path for every data command and `--yes` to delete.
- Reject corrupt, unrelated, unsupported, and unsafe database paths.

This is an expense recorder, not an accounting system. Income, budgets, bank
connections, exchange rates, recurring payments, and a web interface are outside
its scope.

## Install

Use Python 3.12 and a project-local virtual environment. The examples below use
macOS/Linux shell syntax; on Windows, invoke `.venv\Scripts\python.exe` and
`.venv\Scripts\expense.exe` instead of the corresponding `.venv/bin/` programs.

```sh
git clone https://github.com/davidkairu1999/003-personal-expense-tracker.git
cd 003-personal-expense-tracker
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
.venv/bin/expense --version
```

The requirements file pins the development tools; they are not runtime
dependencies. The editable installation makes source changes available without
reinstalling the package. Use `.venv/bin/expense` below, or activate the virtual
environment with `source .venv/bin/activate` to use `expense` directly.

## Use a deliberately chosen database

There is no implicit database in the home or current directory. Pass `--db`
before the subcommand. Its parent directory must already exist. These examples
create a disposable directory and use synthetic records only:

```sh
mkdir -p .qa
.venv/bin/expense --db .qa/demo.db add 12.50 --category groceries --date 2026-11-30 --note "Lunch"
.venv/bin/expense --db .qa/demo.db add 45.00 --category transport --date 2026-11-30
.venv/bin/expense --db .qa/demo.db list
.venv/bin/expense --db .qa/demo.db list --month 2026-11
.venv/bin/expense --db .qa/demo.db list --category groceries
.venv/bin/expense --db .qa/demo.db list --month 2026-11 --category groceries
.venv/bin/expense --db .qa/demo.db edit 1 --amount 15.00
.venv/bin/expense --db .qa/demo.db edit 1 --note ""
.venv/bin/expense --db .qa/demo.db delete 2 --yes
.venv/bin/expense --db .qa/demo.db summary --month 2026-11
```

IDs depend on that database's history. Use `list` to find an existing ID before
editing or deleting it. Deleting the highest committed ID does not make that ID
available for a later expense.

Help and version output do not require a database:

```sh
.venv/bin/expense --help
.venv/bin/expense add --help
.venv/bin/expense --version
.venv/bin/python -m expense_tracker --db .qa/demo.db summary
```

Lists sort by transaction date descending, then ID descending. Summary category
totals use deterministic category ordering. Empty lists and summaries explain
that there are no matching records.

### Input rules

| Field | Accepted values |
| --- | --- |
| Amount | One to nine digits, optionally followed by one or two decimal places; `$0.01` through `$999,999,999.99`; no signs, exponents, surrounding spaces, fractional cents, or silent rounding |
| Category | `groceries`, `transport`, `fitness`, `entertainment`, `housing`, `utilities`, `other`; surrounding whitespace is trimmed and letters are lowercased |
| Date | A real calendar date from `0001-01-01` through `9999-12-31` in exact `YYYY-MM-DD` form, including valid leap days |
| Month | A real calendar month in exact `YYYY-MM` form |
| ID | A positive integer within SQLite's signed 64-bit range |
| Note | Optional text up to 500 characters; Unicode control, formatting, and surrogate characters are rejected, including tabs and newlines |

An edit must provide at least one of `--amount`, `--category`, `--date`, or
`--note`. Empty note text clears a note. Edits preserve the ID and UTC creation
timestamp. Invalid changes do not partially update an expense.

## Database and architecture

The application separates command parsing, validated values, service operations,
and database access:

```text
src/expense_tracker/
  cli.py        argparse, command dispatch, output, exit codes
  models.py     records, money/date/category/note validation
  service.py    validated application operations and parameterized CRUD/summary SQL
  database.py   schema, safe connection lifecycle, explicit write transactions
  __main__.py   python -m expense_tracker entry point
```

The versioned `expenses` table contains:

| Column | Storage and purpose |
| --- | --- |
| `id` | `INTEGER PRIMARY KEY AUTOINCREMENT`; stable ID with no reuse of committed deleted IDs |
| `amount_cents` | `INTEGER NOT NULL`; positive amount within the supported range |
| `category` | `TEXT NOT NULL`; one of the seven categories |
| `expense_date` | `TEXT NOT NULL`; validated ISO calendar date |
| `note` | `TEXT NOT NULL`; empty string when omitted |
| `created_at` | `TEXT NOT NULL`; timezone-aware UTC creation timestamp |

Database constraints supplement Python validation. Date/category indexes support
the filters. Schema identification protects against opening another application's
database as an expense database. See [architecture.md](docs/architecture.md) for
the exact schema, indexes, initialization policy, and transaction choices.

SQL remains visible in the source. Values are bound to `?` placeholders, never
interpolated into executable SQL. For example:

```sql
SELECT id, amount_cents, category, expense_date, note, created_at
FROM expenses
WHERE expense_date >= ? AND expense_date < ? AND category = ?
ORDER BY expense_date DESC, id DESC;

SELECT category, SUM(amount_cents)
FROM expenses
GROUP BY category
ORDER BY category;
```

Month filtering uses the first day of the selected month as an inclusive lower
bound and the next month's first day as an exclusive upper bound. This avoids
guessing how many days a month has. The final supported month, `9999-12`, uses the
exclusive text sentinel `9999-12-32`; that sentinel is a query boundary, never a
stored transaction date.

## Development and verification

After the development installation:

```sh
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest --cov=expense_tracker --cov-branch --cov-report=term-missing --cov-report=json --cov-report=xml
.venv/bin/python -m build --no-isolation
.venv/bin/python scripts/verify_installed.py
```

The suite uses isolated temporary databases and synthetic records. It covers
CRUD, exact money arithmetic, date boundaries, invalid input, schema and path
protection, rollback, persistence, and CLI behavior. GitHub Actions also builds
the source distribution and wheel and verifies the installed package in a clean
environment. See [verification.md](docs/verification.md) for the commands actually
run, test counts, coverage, build evidence, and workflow links; see
[demo.txt](docs/demo.txt) for the actual synthetic terminal transcript.

The installed verification script creates a separate disposable wheel environment
under `.qa/`, installs the built wheel, runs synthetic commands, and records its
transcript in `.qa/installed-demo.txt`.

## Data safety and limitations

- An explicit path is required, but choosing a path is still the operator's
  responsibility. Use a directory you control and inspect commands before running
  them.
- Existing valid databases are read without application writes during `list` and
  `summary`. New or empty databases can be initialized; unrelated or unsupported
  schemas are rejected instead of replaced.
- Database files with multiple hard links, symlink path components, and nonregular
  files are rejected. Any existing SQLite `-journal`, `-wal`, or `-shm` sidecar
  also causes rejection. Close other writers and inspect the database and backup
  situation manually; do not delete a journal just to bypass this check. Only
  SQLite's default DELETE journal mode and the exact supported schema are
  accepted. Out-of-band schema or index changes are outside the contract.
- SQLite transactions protect an individual write operation from partial commit.
  Failure does not cause the application to delete or recreate the database.
- The database is plaintext. There is no encryption, automatic backup, recovery
  service, or synchronization. Back up important data separately while no process
  is writing.
- This local tool is intended for a single operator. SQLite provides its normal
  locks, but the application does not provide advanced concurrent-write
  coordination or protection against a hostile process replacing paths during an
  operation. Use a private directory; avoid shared/network storage.
- Missing database files are created exclusively with owner-only permissions on
  POSIX systems. Existing file permissions are not changed.
- Monetary totals use SQLite integer `SUM`. Extremely large aggregate totals can
  exceed SQLite's signed 64-bit capacity; the command reports an error rather than
  substituting floating-point arithmetic.
- Do not commit databases or real financial records. The demonstration and tests
  use synthetic data. This project has no connection to financial accounts.

## Learn and extend

Start with [the learning guide](docs/learning-guide.md), then trace an add command
from the CLI to SQLite and back. The independent challenge is reserved for the
learner: implement `summary --by-day` with SQL `GROUP BY expense_date`, optional
monthly filtering, chronological daily totals, exact cents, empty handling, and
focused tests. The initial application intentionally does not implement it.

The project remains **Implemented**, not **Completed**, until documentation
review, a personal code walkthrough, and an independently implemented change have
actually been verified.
