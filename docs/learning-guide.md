# Learning guide: from Python records to a relational database

This guide supports a personal code walkthrough. Reading generated documentation
does not itself demonstrate understanding. The documentation review, walkthrough,
and independent change remain pending until you perform them.

Use only synthetic expenses in a disposable database. Run commands through the
project virtual environment, and choose a new explicit path such as
`.qa/learning.db`. Do not use a database containing records you care about for
experiments with SQL or deliberate failures.

## 1. Relational data: tables, rows, and columns

A table describes one kind of entity. Each row in `expenses` represents one
expense. Each column gives a property of that expense: amount, category, date,
note, or creation time. A schema defines the table's structure and rules.

The database can select a subset without loading a whole serialized document
into Python. It can also group rows and compute totals. SQLite is an embedded
relational database engine: the application opens a file through a library rather
than talking to a separate server.

**Prediction exercise:** Three rows contain groceries for 100 cents, transport
for 250 cents, and groceries for 200 cents. Predict the row count, total cents,
and category totals before running a summary. Explain why the number of summary
groups differs from the number of expense records.

## 2. Primary keys and stable identity

`id` is the primary key. It uniquely identifies one expense even when several
expenses have the same date, amount, category, and note. The ID is not the row's
display position. Sorting and filtering can change positions without changing
identity.

SQLite's `AUTOINCREMENT` prevents reuse of committed deleted IDs. Deleting the
record with ID 2 does not entitle the next record to use 2. Gaps are normal, and
the largest ID is not a reliable count. Use `COUNT(*)` for that.

**Prediction exercise:** Add two expenses, delete the second with `--yes`, then
add a third. Predict the new ID and the summary count. Run the commands and explain
both results. Repeat after starting a new CLI process to show that the allocation
state is durable.

## 3. Constraints and validation

Python validation gives useful messages before a database write. Database
constraints protect the stored representation if a caller bypasses part of the
application. `NOT NULL` rejects missing values, the primary key rejects duplicate
IDs, and `CHECK` constraints enforce supported values.

Calendar validation needs more than a string that looks like a date. February 29
is valid in 2024 and invalid in 2025. Month filtering needs correct boundaries,
including December-to-January rollover.

**Prediction exercise:** Classify `2024-02-29`, `2025-02-29`, `2026-2-03`,
`2026-04-31`, and `2026-12-31` before calling the validator. Explain the difference
between matching a format and representing a real date.

**Debugging exercise:** A hypothetical developer removes Python's amount check
but keeps the SQL constraint. What happens when an insert tries to store zero?
Which layer should translate the resulting failure into a CLI error? Inspect the
actual tests before making any changes.

## 4. SQL CRUD

CRUD stands for Create, Read, Update, and Delete:

| Operation | SQL | Application command |
| --- | --- | --- |
| Create | `INSERT` | `add` |
| Read | `SELECT` | `list`, `summary` |
| Update | `UPDATE` | `edit` |
| Delete | `DELETE` | `delete --yes` |

`WHERE` narrows the rows involved. `ORDER BY` specifies result order; a table has
no promise of insertion order. The list uses newest date first, then highest ID
first, making ties predictable.

**Prediction exercise:** Add two expenses dated November 30 and one dated
December 1. Predict `list`, `list --month 2026-11`, and a combined category/month
filter. Explain the effect of ID ordering when the two November dates are equal.

**Debugging exercise:** In a disposable copy of a SQL example, compare
`UPDATE expenses SET note = ? WHERE id = ?` with the same query without `WHERE`.
Predict the consequences before running either. Never try this against an
important database.

## 5. Parameters and SQL injection prevention

SQL syntax and data are separate inputs to the database driver:

```python
connection.execute(
    "SELECT id, note FROM expenses WHERE category = ?",
    (category,),
)
```

The `?` is a placeholder, and the second argument contains values. Python's
single-item tuple needs the comma. Do not use an f-string to put a user value
inside SQL, even when it appears harmless.

A note such as `'); DROP TABLE expenses; --` must be stored as a literal note,
not interpreted as instructions. Parameters handle values, not SQL identifiers:
an editable column name must come from an application-owned whitelist.

**Prediction exercise:** Add that SQL-looking note to a synthetic expense, list
it, and check that summary still works. Find the parameterized insert and explain
why the note did not become executable SQL.

**Interview question:** Why does `ORDER BY ?` not safely let a user choose an
arbitrary column? Explain the distinction between binding a value and choosing a
piece of SQL syntax.

## 6. Transactions and rollback

A transaction groups work into a unit that either commits or rolls back. Changes
are not durable merely because a statement ran. The application commits a
successful operation and rolls back failures.

An edit validates every proposed field before writing. An invalid new category
must not leave a valid new amount partially applied. Connection closure is a
separate responsibility from commit/rollback.

**Prediction exercise:** Edit an existing expense with a valid amount and an
invalid date in one command. Predict the exit status and the next list output.
Verify that the original values remain.

**Debugging exercise:** Find the rollback test. Identify the transaction start,
the deliberate failure, and the assertion made after reopening the database.
Explain why checking only an in-memory return value would be weaker evidence.

## 7. Indexes and query planning

An index stores a searchable ordering of selected columns. A date index helps
date ranges; a category/date index matches the combined filter. Indexes consume
storage and cost work during writes, so adding one to every column is not a
default improvement.

**Investigation:** In a disposable database, use `EXPLAIN QUERY PLAN` before a
date-filtered `SELECT`. Read the plan and identify the selected index. Do not claim
a speedup from the plan alone: performance claims need representative data and
measured runs.

**Interview question:** Why can column order matter in a composite index? Explain
why an index beginning with category can help category-plus-date queries while a
separate date index remains useful.

## 8. Aggregation with COUNT, SUM, and GROUP BY

`COUNT(*)` counts expense rows. `SUM(amount_cents)` adds stored amounts.
`GROUP BY category` creates one aggregate for each category represented in the
filtered rows. `WHERE` filters individual rows before grouping.

An empty `SUM` produces `NULL`; `COALESCE(SUM(amount_cents), 0)` gives the total a
useful empty value. An empty grouped query yields no category rows. The CLI must
present those conditions clearly.

**Prediction exercise:** With groceries of 10 and 20 cents and transport of
100 cents, predict the total, count, and groups. Then filter to an empty month.
Explain why the count is zero and why category groups are absent.

## 9. Integer cents and exact arithmetic

Binary floating-point numbers cannot represent every decimal fraction exactly.
Money input is parsed from text without using floats. The application accepts
only whole cents in its documented range, stores an integer, and formats exactly
two decimal places on output.

`0.10` maps to 10 cents and `0.20` maps to 20 cents, so their sum is exactly 30
cents. `0.001` is not a cent amount; rejecting it avoids an undocumented rounding
policy. USD is the only currency supported.

**Debugging exercise:** A hypothetical change adds `int(float(text) * 100)`.
Explain why this can lose information before the integer conversion. Find a test
that should prevent this change from being accepted.

**Interview question:** Does a per-expense maximum prove every possible total
fits a signed 64-bit integer? Explain the difference between bounds on individual
values and on their sum.

## 10. Separation of concerns and verification

Trace one add operation:

1. The entry point invokes the CLI.
2. The parser identifies the command and arguments.
3. Validation turns text into supported values before data access.
4. The database layer checks the selected database and binds values to SQL.
5. A transaction commits the insert, and the connection closes.
6. The CLI reports the assigned ID.

Then trace a list operation and identify why an existing valid database is opened
read-only. Trace a failed edit and find the point where the request stops.

Unit tests isolate behavior; subprocess tests show that the CLI persists data
across executions. A clean installed-wheel check detects packaging mistakes that
tests importing the source tree may miss. Linting and formatting are useful
checks, but neither proves the financial arithmetic or data-safety behavior.

**Walkthrough questions:**

- Why is `--db` mandatory even when a default location would be convenient?
- What distinguishes an empty database from an unrelated schema?
- Why check both an application identifier and schema version?
- Which parts of database validation are read-only?
- How does a transaction differ from a backup?
- What happens when two processes try to write at once?
- Why are filesystem checks not a complete defense against concurrent path
  replacement?
- Which test proves deleted committed IDs are not reused?
- How do the installed console and module entry points reach the same logic?

## Independent challenge — reserved, not implemented

Add `summary --by-day` yourself after reviewing the existing category summary.

Acceptance criteria:

- Combine the option with the existing optional month filter.
- Use SQL `GROUP BY expense_date`.
- Return daily totals in chronological order.
- Preserve exact integer-cent arithmetic.
- Handle empty results clearly.
- Preserve current summary behavior when the option is omitted.
- Add focused tests for multiple dates, repeated dates, filtering, empty data,
  exact cents, and the unchanged default behavior.

The initial CLI test deliberately verifies that `summary --by-day` is unsupported.
When you implement the challenge, replace that baseline rejection expectation
with tests for the new behavior; keep the other invalid-command checks.

Start by writing down the expected output for a small synthetic dataset. Predict
the query shape before reading hints or requesting implementation assistance.
Keep the change small enough to explain line by line. Run the existing quality
checks and the new focused tests, then record what you changed and why.

Do not set `documentationReviewed`, `personalWalkthrough`, or `independentChange`
to true merely because this guide exists. Completion requires your actual review,
walkthrough, and verified independent implementation.

## References

- [Python 3.12 sqlite3: connections, placeholders, and transactions](https://docs.python.org/3.12/library/sqlite3.html)
- [SQLite AUTOINCREMENT and committed ID reuse](https://www.sqlite.org/autoinc.html)
- [Project architecture](architecture.md)
- [Actual verification evidence](verification.md)
