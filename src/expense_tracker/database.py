"""Conservative SQLite opening, schema verification, and transactions.

Use a private directory: path checks reduce mistakes but cannot defeat a hostile
process replacing filesystem entries concurrently. No recovery deletes files.
"""

import os
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_VERSION = 1
APPLICATION_ID = 0x45585033
TABLE_SQL = """CREATE TABLE expenses (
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
)"""
DATE_INDEX_SQL = (
    "CREATE INDEX expenses_date_idx ON expenses (expense_date DESC, id DESC)"
)
CATEGORY_INDEX_SQL = (
    "CREATE INDEX expenses_category_date_idx "
    "ON expenses (category, expense_date DESC, id DESC)"
)
SCHEMA_SQL = (TABLE_SQL, DATE_INDEX_SQL, CATEGORY_INDEX_SQL)
EXPECTED_SCHEMA = {
    ("table", "expenses"): TABLE_SQL,
    ("table", "sqlite_sequence"): "CREATE TABLE sqlite_sequence(name,seq)",
    ("index", "expenses_date_idx"): DATE_INDEX_SQL,
    ("index", "expenses_category_date_idx"): CATEGORY_INDEX_SQL,
}


class DatabaseError(RuntimeError):
    """A database could not be used without violating its safety contract."""


def _safe_path(value: str | Path) -> Path:
    path = Path(value).absolute()
    # Inspect before resolving so symlinks cannot disappear during resolution.
    for component in reversed((path, *path.parents)):
        if component.is_symlink():
            raise DatabaseError("database path must not contain symbolic links")
    if not path.parent.is_dir():
        raise DatabaseError("database parent directory must already exist")
    if path.exists():
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise DatabaseError("database must be a regular file with one hard link")
        # SQLite can create WAL sidecars even on a mode=ro connection. Inspect
        # the documented read/write format bytes before letting SQLite open it.
        with path.open("rb") as database_file:
            header = database_file.read(100)
        if header.startswith(b"SQLite format 3\0") and (
            header[18:19] == b"\x02" or header[19:20] == b"\x02"
        ):
            raise DatabaseError("only the default DELETE journal mode is supported")
    for suffix in ("-journal", "-wal", "-shm"):
        sidecar = Path(str(path) + suffix)
        if sidecar.exists() or sidecar.is_symlink():
            raise DatabaseError(
                "SQLite sidecar exists; close other writers "
                "and inspect it before retrying"
            )
    return path.resolve()


def _connect(path: Path, *, readonly: bool) -> sqlite3.Connection:
    mode = "ro" if readonly else "rw"
    connection = sqlite3.connect(
        path.as_uri() + f"?mode={mode}", uri=True, isolation_level=None, timeout=5
    )
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA trusted_schema = OFF")
        if readonly:
            connection.execute("PRAGMA query_only = ON")
        return connection
    except BaseException:
        connection.close()
        raise


def _schema_state(connection: sqlite3.Connection) -> str:
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    application = connection.execute("PRAGMA application_id").fetchone()[0]
    rows = connection.execute("SELECT type, name, sql FROM sqlite_master").fetchall()
    if connection.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
        raise DatabaseError("only the default DELETE journal mode is supported")
    if connection.execute("PRAGMA quick_check").fetchall()[0][0] != "ok":
        raise DatabaseError("database integrity check failed")
    if not rows and version == 0 and application == 0:
        return "empty"
    if application != APPLICATION_ID:
        raise DatabaseError("unrelated database: application identity does not match")
    if version != SCHEMA_VERSION:
        raise DatabaseError(f"unsupported database schema version: {version}")
    actual = {(row["type"], row["name"]): row["sql"] for row in rows}
    if actual.keys() != EXPECTED_SCHEMA.keys() or any(
        actual[key] != sql for key, sql in EXPECTED_SCHEMA.items()
    ):
        raise DatabaseError("database schema differs from the supported expense schema")
    return "valid"


@contextmanager
def transaction(
    connection: sqlite3.Connection, *, write: bool = True
) -> Iterator[None]:
    """Commit a unit of work or roll it back on any exception."""
    connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


@contextmanager
def open_database(
    value: str | Path, *, write: bool = False
) -> Iterator[sqlite3.Connection]:
    """Initialize only empty files; never mutate an existing database for reads."""
    connection = None
    try:
        path = _safe_path(value)
        if not path.exists():
            # Exclusive creation preserves an entry that appears after our check.
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
        connection = _connect(path, readonly=True)
        state = _schema_state(connection)
        if state == "empty":
            connection.close()
            _safe_path(path)
            connection = _connect(path, readonly=False)
            with transaction(connection):
                # Recheck under the write lock before initializing.
                if _schema_state(connection) == "empty":
                    for statement in SCHEMA_SQL:
                        connection.execute(statement)
                    connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            connection.close()
            connection = _connect(path, readonly=True)
            _schema_state(connection)
        if write:
            connection.close()
            _safe_path(path)
            connection = _connect(path, readonly=False)
            _schema_state(connection)
        yield connection
    except (OSError, sqlite3.Error) as error:
        raise DatabaseError(f"cannot use database: {error}") from error
    finally:
        if connection is not None:
            connection.close()
