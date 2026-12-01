"""CLI parsing, errors, and separate-process installed entry points."""

import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from expense_tracker import __version__
from expense_tracker.cli import main


def invoke(capsys, arguments):
    try:
        code = main(arguments)
    except SystemExit as error:
        code = error.code
    output = capsys.readouterr()
    return code, output.out, output.err


@pytest.mark.parametrize(
    "arguments", [["--help"], ["--version"], ["add", "--help"], ["summary", "--help"]]
)
def test_help_and_version_need_no_database(capsys, tmp_path, monkeypatch, arguments):
    monkeypatch.chdir(tmp_path)
    code, out, err = invoke(capsys, arguments)
    assert code == 0
    assert out
    assert not err
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["unknown"],
        ["list"],
        ["summary"],
        ["add", "1", "--category", "other", "--date", "2026-11-30"],
        ["edit", "1", "--amount", "2"],
        ["delete", "1", "--yes"],
    ],
)
def test_commands_require_explicit_database(capsys, tmp_path, monkeypatch, arguments):
    monkeypatch.chdir(tmp_path)
    code, _, err = invoke(capsys, arguments)
    assert code == 2
    assert err
    assert list(tmp_path.iterdir()) == []


def test_cli_round_trip_and_clear_output(capsys, tmp_path):
    path = tmp_path.resolve() / "cli.db"
    prefix = ["--db", str(path)]
    code, out, err = invoke(capsys, prefix + ["list"])
    assert code == 0
    assert "no expenses" in out.lower()
    assert not err
    code, out, err = invoke(
        capsys,
        prefix
        + [
            "add",
            "0.10",
            "--category",
            "groceries",
            "--date",
            "2026-11-30",
            "--note",
            "Synthetic apple",
        ],
    )
    assert code == 0 and not err
    assert "1" in out
    code, _, err = invoke(
        capsys,
        prefix + ["add", "0.20", "--category", "groceries", "--date", "2026-11-30"],
    )
    assert code == 0 and not err
    code, out, err = invoke(capsys, prefix + ["summary", "--month", "2026-11"])
    assert code == 0 and not err
    assert "$0.30" in out
    assert "groceries" in out
    code, out, err = invoke(
        capsys, prefix + ["list", "--month", "2026-11", "--category", "groceries"]
    )
    assert code == 0 and not err
    assert "Synthetic apple" in out
    assert "$0.10" in out
    code, _, err = invoke(
        capsys, prefix + ["edit", "1", "--amount", "1.50", "--note", "Edited"]
    )
    assert code == 0 and not err
    code, out, _ = invoke(capsys, prefix + ["list"])
    assert code == 0 and "$1.50" in out and "Edited" in out
    code, _, err = invoke(capsys, prefix + ["delete", "2", "--yes"])
    assert code == 0 and not err
    code, out, err = invoke(capsys, prefix + ["summary", "--month", "2025-01"])
    assert code == 0 and not err
    assert "$0.00" in out
    assert "no expenses" in out.lower()


@pytest.mark.parametrize(
    "arguments",
    [
        ["delete", "1"],
        ["edit", "1"],
        ["summary", "--by-day"],
        ["add", "1", "--category", "other", "--date", "2026-11-30", "--unexpected"],
    ],
)
def test_rejected_command_does_not_create_database(capsys, tmp_path, arguments):
    path = tmp_path.resolve() / "not-created.db"
    code, _, err = invoke(capsys, ["--db", str(path), *arguments])
    assert code == 2
    assert err
    assert not path.exists()


@pytest.mark.parametrize(
    "arguments",
    [
        ["add", "0", "--category", "other", "--date", "2026-11-30"],
        ["add", "1", "--category", "bad", "--date", "2026-11-30"],
        ["add", "1", "--category", "other", "--date", "2026-02-29"],
        ["list", "--month", "bad"],
        ["edit", "0", "--amount", "2"],
    ],
)
def test_validation_errors_return_one(capsys, tmp_path, arguments):
    path = tmp_path.resolve() / "not-created.db"
    code, _, err = invoke(capsys, ["--db", str(path), *arguments])
    assert code == 1
    assert "error" in err.lower()
    assert "traceback" not in err.lower()
    assert not path.exists()


def test_corrupt_database_reports_error_without_traceback(capsys, tmp_path):
    path = tmp_path.resolve() / "corrupt.db"
    path.write_bytes(b"Synthetic invalid SQLite")
    before = path.read_bytes()
    code, _, err = invoke(capsys, ["--db", str(path), "list"])
    assert code == 1
    assert "error" in err.lower()
    assert "traceback" not in err.lower()
    assert path.read_bytes() == before


def test_separate_process_persistence_and_both_entry_points(tmp_path):
    path = tmp_path.resolve() / "process.db"
    console = Path(sys.executable).parent / "expense"
    assert console.is_file(), (
        "Run tests in the project environment after installing the package."
    )
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)

    def run(command):
        return subprocess.run(
            command,
            cwd=tmp_path,
            env=environment,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )

    added = run(
        [
            str(console),
            "--db",
            str(path),
            "add",
            "12.50",
            "--category",
            "groceries",
            "--date",
            "2026-11-30",
            "--note",
            "Synthetic process record",
        ]
    )
    assert added.returncode == 0, added.stderr
    listed = run([sys.executable, "-m", "expense_tracker", "--db", str(path), "list"])
    assert listed.returncode == 0, listed.stderr
    assert "Synthetic process record" in listed.stdout
    assert "$12.50" in listed.stdout
    version = run([str(console), "--version"])
    assert version.returncode == 0
    assert __version__ in version.stdout
    with closing(sqlite3.connect(path)) as connection:
        assert (
            connection.execute("SELECT amount_cents FROM expenses").fetchone()[0]
            == 1250
        )
