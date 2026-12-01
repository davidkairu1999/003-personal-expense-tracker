"""Database safety and transactions use only synthetic temporary files."""

import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

import pytest

from expense_tracker.database import DatabaseError, open_database, transaction
from expense_tracker.service import ExpenseService


@contextmanager
def raw_connection(path):
    with closing(sqlite3.connect(path)) as connection, connection:
        yield connection


@pytest.fixture
def database_path(tmp_path):
    path = tmp_path.resolve() / "expenses.db"
    ExpenseService(path).add("1", "other", "2026-11-30", "Synthetic")
    return path


def snapshot(path):
    stat = path.stat()
    return path.read_bytes(), stat.st_mtime_ns, stat.st_size


@pytest.mark.parametrize("initial", ["missing", "zero_bytes", "empty_sqlite"])
def test_initialize_new_or_empty_database(tmp_path, initial):
    path = tmp_path.resolve() / "expenses.db"
    if initial == "zero_bytes":
        path.touch()
    elif initial == "empty_sqlite":
        with raw_connection(path) as connection:
            connection.execute("VACUUM")
    assert ExpenseService(path).list() == []
    with raw_connection(path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(expenses)")}
        assert columns == {
            "id",
            "amount_cents",
            "category",
            "expense_date",
            "note",
            "created_at",
        }
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert connection.execute("PRAGMA application_id").fetchone()[0] != 0
        indexes = connection.execute("PRAGMA index_list(expenses)").fetchall()
        assert len(indexes) >= 2
    assert ExpenseService(path).summary().count == 0


def test_reads_preserve_existing_database_bytes_and_mtime(database_path):
    before = snapshot(database_path)
    files_before = sorted(p.name for p in database_path.parent.iterdir())
    service = ExpenseService(database_path)
    assert len(service.list()) == 1
    assert service.list(month="2026-11", category="other")
    assert service.summary().total_cents == 100
    assert service.summary(month="2026-11").count == 1
    assert snapshot(database_path) == before
    assert sorted(p.name for p in database_path.parent.iterdir()) == files_before


def test_read_connection_refuses_writes_and_closes(database_path):
    with open_database(database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("DELETE FROM expenses")
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")
    assert ExpenseService(database_path).summary().count == 1


def test_unrelated_database_is_never_changed(tmp_path):
    path = tmp_path.resolve() / "unrelated.db"
    with raw_connection(path) as connection:
        connection.execute("CREATE TABLE unrelated (message TEXT NOT NULL)")
        connection.execute(
            "INSERT INTO unrelated VALUES (?)", ("Synthetic unrelated data",)
        )
    before = snapshot(path)
    service = ExpenseService(path)
    with pytest.raises(DatabaseError):
        service.list()
    with pytest.raises(DatabaseError):
        service.add("1", "other", "2026-11-30")
    assert snapshot(path) == before
    with raw_connection(path) as connection:
        assert (
            connection.execute("SELECT message FROM unrelated").fetchone()[0]
            == "Synthetic unrelated data"
        )


def test_corrupt_file_is_not_recovered_or_deleted(tmp_path):
    path = tmp_path.resolve() / "corrupt.db"
    path.write_bytes(b"Synthetic invalid SQLite database\x00" * 10)
    before = snapshot(path)
    with pytest.raises(DatabaseError):
        ExpenseService(path).list()
    with pytest.raises(DatabaseError):
        ExpenseService(path).add("1", "other", "2026-11-30")
    assert snapshot(path) == before


@pytest.mark.parametrize(
    "change",
    [
        "PRAGMA user_version = 2",
        "PRAGMA application_id = 0",
        "ALTER TABLE expenses ADD COLUMN unexpected TEXT",
        "CREATE TABLE unrelated (id INTEGER)",
        "CREATE TRIGGER unexpected AFTER INSERT ON expenses "
        "BEGIN DELETE FROM expenses; END",
    ],
)
def test_changed_or_unsupported_schema_is_rejected_without_mutation(
    database_path, change
):
    with raw_connection(database_path) as connection:
        connection.execute(change)
    before = snapshot(database_path)
    with pytest.raises(DatabaseError):
        ExpenseService(database_path).list()
    with pytest.raises(DatabaseError):
        ExpenseService(database_path).add("2", "other", "2026-11-30")
    assert snapshot(database_path) == before


@pytest.mark.parametrize("amount", [0, -1, 100000000000, 1.5])
def test_database_amount_constraints_protect_raw_sql(database_path, amount):
    with open_database(database_path, write=True) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            with transaction(connection):
                connection.execute(
                    "INSERT INTO expenses "
                    "(amount_cents, category, expense_date, note, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (amount, "other", "2026-11-30", "", "2026-12-01T00:00:00+00:00"),
                )
    assert ExpenseService(database_path).summary().count == 1


def test_transaction_rolls_back_every_write_on_integrity_failure(database_path):
    before = ExpenseService(database_path).list()
    with open_database(database_path, write=True) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            with transaction(connection):
                connection.execute(
                    "UPDATE expenses SET amount_cents = ? WHERE id = ?",
                    (200, before[0].id),
                )
                connection.execute(
                    "UPDATE expenses SET amount_cents = ? WHERE id = ?",
                    (-1, before[0].id),
                )
        assert not connection.in_transaction
    assert ExpenseService(database_path).list() == before


def test_transaction_rolls_back_non_sql_exception(database_path):
    before = ExpenseService(database_path).list()
    with open_database(database_path, write=True) as connection:
        with pytest.raises(RuntimeError, match="synthetic failure"):
            with transaction(connection):
                connection.execute("DELETE FROM expenses")
                raise RuntimeError("synthetic failure")
        assert not connection.in_transaction
    assert ExpenseService(database_path).list() == before


def test_transaction_commits_successful_write(database_path):
    with open_database(database_path, write=True) as connection:
        with transaction(connection):
            connection.execute(
                "UPDATE expenses SET note = ?", ("Committed synthetic note",)
            )
    assert ExpenseService(database_path).list()[0].note == "Committed synthetic note"


def test_database_symlink_is_rejected(database_path):
    alias = database_path.with_name("alias.db")
    alias.symlink_to(database_path)
    before = snapshot(database_path)
    with pytest.raises(DatabaseError):
        ExpenseService(alias).add("2", "other", "2026-11-30")
    assert snapshot(database_path) == before
    assert alias.is_symlink()


def test_broken_symlink_is_rejected(tmp_path):
    target = tmp_path.resolve() / "absent.db"
    alias = tmp_path.resolve() / "alias.db"
    alias.symlink_to(target)
    with pytest.raises(DatabaseError):
        ExpenseService(alias).list()
    assert alias.is_symlink()
    assert not target.exists()


def test_symlink_parent_is_rejected(database_path):
    alias = database_path.parent / "directory-alias"
    alias.symlink_to(database_path.parent, target_is_directory=True)
    before = snapshot(database_path)
    with pytest.raises(DatabaseError):
        ExpenseService(alias / database_path.name).summary()
    assert snapshot(database_path) == before


def test_directory_database_path_is_rejected(tmp_path):
    with pytest.raises(DatabaseError):
        ExpenseService(tmp_path.resolve()).list()


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_symlink_sidecars_are_rejected(database_path, suffix):
    target = database_path.with_name("synthetic-sidecar-target")
    target.write_text("Synthetic sidecar target")
    sidecar = Path(str(database_path) + suffix)
    sidecar.symlink_to(target)
    before = snapshot(database_path)
    with pytest.raises(DatabaseError):
        ExpenseService(database_path).add("2", "other", "2026-11-30")
    assert snapshot(database_path) == before
    assert target.read_text() == "Synthetic sidecar target"


def test_hardlinked_database_is_rejected(database_path):
    alias = database_path.with_name("hardlink.db")
    os.link(database_path, alias)
    before = snapshot(database_path)
    with pytest.raises(DatabaseError):
        ExpenseService(alias).add("2", "other", "2026-11-30")
    assert snapshot(database_path) == before


def test_fifo_database_path_is_rejected(tmp_path):
    path = tmp_path.resolve() / "fifo.db"
    os.mkfifo(path)
    with pytest.raises(DatabaseError):
        ExpenseService(path).list()


def test_sqlite_automatic_rollback_preserves_original_exception():
    connection = sqlite3.connect(":memory:", isolation_level=None)
    try:
        connection.execute("CREATE TABLE synthetic (id INTEGER)")
        connection.execute(
            "CREATE TRIGGER rollback_insert BEFORE INSERT ON synthetic "
            "BEGIN SELECT RAISE(ROLLBACK, 'synthetic automatic rollback'); END"
        )
        with pytest.raises(
            sqlite3.IntegrityError, match="synthetic automatic rollback"
        ):
            with transaction(connection):
                connection.execute("INSERT INTO synthetic VALUES (?)", (1,))
        assert not connection.in_transaction
        assert connection.execute("SELECT COUNT(*) FROM synthetic").fetchone()[0] == 0
    finally:
        connection.close()


@pytest.mark.parametrize(
    "failure", ["PRAGMA trusted_schema = OFF", "PRAGMA query_only = ON"]
)
def test_failed_connection_setup_closes_connection(database_path, monkeypatch, failure):
    import expense_tracker.database as database

    opened = []
    original_connect = sqlite3.connect

    class FailingConnection(sqlite3.Connection):
        was_closed = False

        def execute(self, sql, parameters=()):
            if sql == failure:
                raise sqlite3.OperationalError("synthetic configuration failure")
            return super().execute(sql, parameters)

        def close(self):
            self.was_closed = True
            super().close()

    def connect(*args, **kwargs):
        connection = original_connect(*args, **kwargs, factory=FailingConnection)
        opened.append(connection)
        return connection

    monkeypatch.setattr(database.sqlite3, "connect", connect)
    with pytest.raises(
        sqlite3.OperationalError, match="synthetic configuration failure"
    ):
        database._connect(database_path, readonly=True)
    assert len(opened) == 1
    assert opened[0].was_closed


def test_failed_initialization_leaves_no_partial_schema(tmp_path, monkeypatch):
    import expense_tracker.database as database

    path = tmp_path.resolve() / "failed-initialization.db"
    monkeypatch.setattr(database, "SCHEMA_SQL", (database.TABLE_SQL, "INVALID SQL"))
    with pytest.raises(DatabaseError):
        ExpenseService(path).list()
    assert path.exists(), "Recovery must not delete the user's selected file."
    with raw_connection(path) as connection:
        assert connection.execute("SELECT name FROM sqlite_master").fetchall() == []
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 0


def test_missing_parent_directory_is_reported_without_creating_it(tmp_path):
    parent = tmp_path.resolve() / "missing"
    with pytest.raises(DatabaseError, match="parent directory"):
        ExpenseService(parent / "expenses.db").list()
    assert not parent.exists()


def test_uri_special_characters_in_filename_are_literal(tmp_path):
    path = tmp_path.resolve() / "synthetic ?mode=ro#ledger.db"
    record = ExpenseService(path).add("1", "other", "2026-11-30")
    assert path.is_file()
    assert ExpenseService(path).list() == [record]


def test_regular_sqlite_sidecar_is_preserved_and_rejected(database_path):
    sidecar = Path(str(database_path) + "-journal")
    sidecar.write_bytes(b"synthetic interrupted journal")
    before = snapshot(database_path)
    with pytest.raises(DatabaseError, match="sidecar"):
        ExpenseService(database_path).list()
    assert snapshot(database_path) == before
    assert sidecar.read_bytes() == b"synthetic interrupted journal"


def test_non_default_journal_mode_is_rejected(database_path):
    with raw_connection(database_path) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
    before = snapshot(database_path)
    with pytest.raises(DatabaseError):
        ExpenseService(database_path).list()
    assert snapshot(database_path) == before


@pytest.mark.parametrize("contents", ["empty", "expenses", "unrelated"])
def test_wal_database_rejection_does_not_create_sidecars(tmp_path, contents):
    path = tmp_path.resolve() / "wal.db"
    if contents == "expenses":
        ExpenseService(path).add("1", "other", "2026-11-30")
    with raw_connection(path) as connection:
        if contents == "unrelated":
            connection.execute("CREATE TABLE unrelated (value TEXT)")
        assert connection.execute("PRAGMA journal_mode = WAL").fetchone()[0] == "wal"
    files_before = sorted(p.name for p in path.parent.iterdir())
    assert files_before == ["wal.db"], "SQLite must close before testing refusal."
    before = snapshot(path)
    with pytest.raises(DatabaseError):
        ExpenseService(path).list()
    assert snapshot(path) == before
    assert sorted(p.name for p in path.parent.iterdir()) == files_before


def test_corrupt_empty_database_is_rejected_before_initialization(tmp_path):
    path = tmp_path.resolve() / "corrupt-empty.db"
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("VACUUM")
        data = bytearray(connection.serialize())
    # The header claims a freelist page beyond this one-page empty database.
    data[32:36] = (2).to_bytes(4, "big")
    data[36:40] = (1).to_bytes(4, "big")
    path.write_bytes(data)
    with raw_connection(path) as connection:
        assert connection.execute("SELECT name FROM sqlite_master").fetchall() == []
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 0
        assert connection.execute("PRAGMA application_id").fetchone()[0] == 0
        assert connection.execute("PRAGMA quick_check").fetchone()[0] != "ok"
    before = snapshot(path)
    files_before = sorted(p.name for p in path.parent.iterdir())
    service = ExpenseService(path)
    with pytest.raises(DatabaseError):
        service.list()
    assert snapshot(path) == before
    assert sorted(p.name for p in path.parent.iterdir()) == files_before
    with pytest.raises(DatabaseError):
        service.add("1", "other", "2026-11-30")
    assert snapshot(path) == before
    assert sorted(p.name for p in path.parent.iterdir()) == files_before
