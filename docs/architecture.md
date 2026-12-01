# Architecture and database design

## Scope and boundaries

Personal Expense Tracker is a local, single-operator Python CLI. Its durable data
is a deliberately selected SQLite file. Python 3.12 supplies `sqlite3`, decimal
arithmetic, argument parsing, dates, paths, and records without external runtime
dependencies. Development tools are pinned separately.

The dependency direction is:

```text
console command / module entry point
                 |
                cli
                 |
              service
              /     \
           models  database
```

`cli.py` translates arguments into operations and presents results.
`models.py` defines records and reusable validation. `service.py` validates the
whole request before database work, coordinates operations, and keeps the CRUD
and summary SQL next to the operation using it. `database.py` owns safe
connections, schema SQL and checks, and the write transaction helper. SQL is
deliberately visible; an ORM would hide the concepts this project is intended to
teach.

## Why SQLite

Expenses naturally form rows with the same columns. SQL expresses filtering,
ordering, updates, deletion, and category aggregation directly. SQLite bundles
these capabilities into an embedded database engine without a server process or
account setup. Python's [sqlite3 documentation](https://docs.python.org/3.12/library/sqlite3.html)
describes the connection and parameter-binding interface used here.

Project 001 stores a document in JSON, validates it, and replaces the complete
file when persisting a change. That is a useful design for a small collection and
for learning serialization. This project introduces a relational schema,
database constraints, indexed queries, and transactions. A write changes rows
through SQL, while the engine manages durable storage and rollback. SQLite is
not simply a different syntax for loading an entire JSON document into memory.

| Concern | Project 001 JSON approach | Project 003 SQLite approach |
| --- | --- | --- |
| Structure | A document with task records and metadata | A versioned table with typed columns and constraints |
| Stable IDs | Application-maintained next-ID counter | SQLite `AUTOINCREMENT` and `sqlite_sequence` |
| Retrieval | Parse the document, then inspect records | SQL `SELECT`, `WHERE`, and `ORDER BY` |
| Aggregation | Application iteration | SQL `COUNT`, `SUM`, and `GROUP BY` |
| Persistence | Atomic whole-file replacement | Explicit database transactions |
| Scaling tradeoff | Simple, readable file format | More schema discipline and query capabilities |

## Money representation

The public input is decimal text, validated exactly with `Decimal`. It accepts one
to nine ASCII digits and an optional decimal point with one or two digits. Signs,
exponents, surrounding whitespace, and additional decimal places are rejected.
The supported amount range
is `$0.01` through `$999,999,999.99`. The database stores `1` through
`99,999,999,999` integer cents. Fractional-cent input is rejected, not rounded.
Negative values, zero, invalid numbers, NaN, infinity, and out-of-range values
are rejected.

For example, `0.10` becomes `10` and `0.20` becomes `20`. Adding their stored
values gives `30`, which is formatted as `$0.30`. No stage needs a binary float.
Display formatting uses integer dollars and the two-digit remainder.

SQL `SUM` retains integer arithmetic for integer amounts. Per-record limits keep
individual values comfortably below SQLite's signed 64-bit maximum. A sufficiently
large collection can still overflow an aggregate; this remains an explicit error.
The application does not switch to a float to conceal overflow.

## Table and identity

The table definition is:

```sql
CREATE TABLE expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    amount_cents INTEGER NOT NULL CHECK (
        typeof(amount_cents) = 'integer' AND amount_cents BETWEEN 1 AND 99999999999
    ),
    category TEXT NOT NULL CHECK (category IN (
        'groceries', 'transport', 'fitness', 'entertainment',
        'housing', 'utilities', 'other'
    )),
    expense_date TEXT NOT NULL CHECK (
        length(expense_date) = 10 AND
        expense_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
    ),
    note TEXT NOT NULL CHECK (length(note) <= 500),
    created_at TEXT NOT NULL
);
```

Python validation supplies calendar-aware date checks and safe note handling;
the SQL date constraint checks shape rather than proving the date exists. Required
fields cannot be null, the amount must be a positive integer within the supported
range, and categories must come from the fixed supported set.

`AUTOINCREMENT` is deliberate. It prevents reuse of a previously committed ID
after deletion, even when the removed row had the highest ID. It costs a small
amount of bookkeeping through `sqlite_sequence`. Rolled-back IDs do not have this
guarantee; gaps are allowed. IDs identify records, not a count of records. These
semantics follow [SQLite's AUTOINCREMENT documentation](https://www.sqlite.org/autoinc.html).

The database carries `PRAGMA application_id = 0x45585033` (the application marker)
and `PRAGMA user_version = 1` (the schema version). The opener
checks the schema rather than trusting the filename. Unknown versions, unrelated
tables, incompatible schema objects, or corrupt SQLite content are rejected.
There is no automatic migration from an unknown schema and no destructive
"repair" that deletes or replaces a user's database. The accepted schema is an
exact whitelist of the table, SQLite's `sqlite_sequence`, and the two indexes.
An extra table, trigger, or index, or changed schema SQL, is rejected even when
the version marker remains 1. The opener also performs SQLite `quick_check`.

## Queries and indexes

All user-supplied values go into bound parameters. Optional query fragments and
editable column names come from code-owned whitelists. A note containing an SQL
statement remains text stored in the `note` column.

The main operations use:

```sql
INSERT INTO expenses (amount_cents, category, expense_date, note, created_at)
VALUES (?, ?, ?, ?, ?);

SELECT id, amount_cents, category, expense_date, note, created_at
FROM expenses
WHERE expense_date >= ? AND expense_date < ? AND category = ?
ORDER BY expense_date DESC, id DESC;

UPDATE expenses SET amount_cents = ? WHERE id = ?;

DELETE FROM expenses WHERE id = ?;

SELECT COUNT(*), COALESCE(SUM(amount_cents), 0)
FROM expenses;

SELECT category, SUM(amount_cents)
FROM expenses
GROUP BY category
ORDER BY category;
```

The actual list query includes only the requested fixed filter clauses. Summary
queries apply the same optional month range before aggregation. SQL, rather than
Python loops over every expense, computes totals and groups.

ISO dates sort chronologically because their year, month, and day fields have
fixed widths. November 2026 uses `expense_date >= '2026-11-01'` and
`expense_date < '2026-12-01'`. December crosses into January of the next year.
Calendar validation happens before query construction, so malformed month text
does not become SQL. `9999-12` is the final supported month: its exclusive upper
bound is the text sentinel `9999-12-32`, which sorts after every valid stored date
in that month. It is never passed to Python as an actual date or stored as one.

The indexes are:

```sql
CREATE INDEX expenses_date_idx ON expenses (expense_date DESC, id DESC);
CREATE INDEX expenses_category_date_idx
ON expenses (category, expense_date DESC, id DESC);
```

These support the unfiltered ordering and common filter patterns. An index stores
a secondary ordering that SQLite can search without
examining every row. It consumes space and adds maintenance work to writes. This
project does not claim a benchmarked performance improvement; the indexes reflect
the query patterns and are a learning opportunity for `EXPLAIN QUERY PLAN`.

## Connection and transaction lifecycle

Every operation uses a bounded connection lifetime. Existing valid databases are
opened with SQLite URI `mode=ro` and `PRAGMA query_only = ON` for list and summary
operations. Read commands do not rewrite the
schema, update timestamps, or store derived summaries. A missing or empty database
may be initialized at the explicitly selected location.

The opener checks schema identity before allowing writes. Write operations begin
`BEGIN IMMEDIATE`, perform the change, and issue `COMMIT` only on success.
Failures issue `ROLLBACK`. An edit changes only
the supplied fields and preserves the ID and creation timestamp. If an ID does
not exist, edit and delete report that fact. Connection closure is reliable on
success and error paths; a transaction context alone is not a connection-closing
mechanism.

The summary count/total and category queries share an explicit read transaction,
so they describe one snapshot. The transaction helper also rolls back that read
transaction on an error. New schema creation and schema metadata are
committed as one initialization unit, after rechecking emptiness under the write
lock.
The application never deletes a database as error recovery. SQLite manages its
transaction journal, and the application reports database errors with a useful
CLI exit status.

## Filesystem and trust model

The path is mandatory for every data command. The parent directory must already
exist. Symlink components, nonregular files, and existing database files with
multiple hard links are rejected. Missing files are created exclusively with
POSIX mode `0600` so an existing entry is not overwritten; existing permissions
are not rewritten. Path
checks reduce accidental access to another file; they are not a security boundary
against another process changing directory entries between checks and use.

Use a private directory under the operator's control. The design does not claim
cross-process transactional behavior for filesystem path checks, does not support
untrusted shared storage, and does not coordinate multiple application writers
beyond SQLite's normal locking. Plaintext storage and manual backup remain
explicit limitations.

Only SQLite's default DELETE journal mode is supported. An existing `-journal`,
`-wal`, or `-shm` file causes refusal, including a regular sidecar. This conservative
policy prevents the CLI from treating an active writer or a recovery situation as
an ordinary database open. SQLite can create WAL sidecars even when opening with
`mode=ro`, so the path check reads the raw database header before SQLite connects.
The [documented header format bytes](https://www.sqlite.org/fileformat.html#the_database_header)
at offsets 18 and 19 identify WAL mode with value 2; either value triggers refusal.
This avoids read commands creating WAL sidecars or performing journal recovery.
Close other processes and inspect/backup manually; the application never removes
a sidecar to force an open.

## Learning boundary

The application includes category summaries. Daily grouping belongs to the
learner's reserved `summary --by-day` challenge. It must not be counted as an
implemented feature or a completed learning outcome until independently built
and verified. The test and release evidence is maintained in
[verification.md](verification.md), not inferred from the architecture.
