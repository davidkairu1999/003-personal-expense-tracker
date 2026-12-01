"""Build first, then exercise only an installed wheel in an isolated environment."""

import os
import shlex
import sqlite3
import subprocess
import tempfile
import venv
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    wheels = list((root / "dist").glob("*.whl"))
    if len(wheels) != 1:
        raise SystemExit("Expected one wheel in dist; build with python -m build.")
    qa = root / ".qa"
    qa.mkdir(exist_ok=True)
    transcript = [
        "ACTUAL INSTALLED-WHEEL DEMONSTRATION — SYNTHETIC DATA ONLY",
        "Temporary database path normalized to .qa/demo.db.",
        "",
    ]
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    with tempfile.TemporaryDirectory(prefix="wheel-", dir=qa) as temporary:
        work = Path(temporary).resolve()
        environment = work / "env"
        venv.EnvBuilder(with_pip=True).create(environment)
        binaries = environment / ("Scripts" if os.name == "nt" else "bin")
        python = binaries / ("python.exe" if os.name == "nt" else "python")
        expense = binaries / ("expense.exe" if os.name == "nt" else "expense")
        subprocess.run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "--no-index",
                "--no-deps",
                str(wheels[0]),
            ],
            check=True,
            cwd=work,
            env=env,
        )
        subprocess.run(
            [
                str(python),
                "-c",
                "from importlib.metadata import distribution; "
                "from pathlib import Path; import expense_tracker, sys; "
                "assert Path(expense_tracker.__file__).is_relative_to(sys.prefix); "
                'assert not distribution("project100-expense-tracker").requires',
            ],
            check=True,
            cwd=work,
            env=env,
        )
        db = work / "demo.db"

        def command(*args: str, expected: int = 0, module: bool = False) -> str:
            prefix = (
                [str(python), "-m", "expense_tracker"] if module else [str(expense)]
            )
            result = subprocess.run(
                prefix + list(args), cwd=work, env=env, capture_output=True, text=True
            )
            shown = ["python", "-m", "expense_tracker"] if module else ["expense"]
            shown.extend(".qa/demo.db" if a == str(db) else a for a in args)
            transcript.append("$ " + shlex.join(shown))
            transcript.append(
                "\n".join(
                    line.rstrip()
                    for line in (result.stdout + result.stderr).strip().splitlines()
                )
            )
            transcript.append(f"[exit {result.returncode}]\n")
            assert result.returncode == expected, result.stdout + result.stderr
            return result.stdout

        command("--version")
        command("--version", module=True)
        command("--help")
        command("list", expected=2)
        assert not db.exists()
        command("--db", str(db), "summary")
        command(
            "--db",
            str(db),
            "add",
            "12.50",
            "--category",
            "groceries",
            "--date",
            "2026-11-30",
            "--note",
            "Synthetic lunch",
        )
        command(
            "--db",
            str(db),
            "add",
            "45.00",
            "--category",
            "transport",
            "--date",
            "2026-11-30",
        )
        command("--db", str(db), "list")
        command("--db", str(db), "edit", "1", "--amount", "15.00")
        command("--db", str(db), "delete", "2", "--yes")
        command(
            "--db",
            str(db),
            "add",
            "0.10",
            "--category",
            "other",
            "--date",
            "2026-11-30",
        )
        command(
            "--db",
            str(db),
            "add",
            "0.20",
            "--category",
            "other",
            "--date",
            "2026-12-01",
        )
        command("--db", str(db), "list", "--month", "2026-11", "--category", "other")
        output = command("--db", str(db), "summary")
        assert "15.30" in output and "0.30" in output
        output = command("--db", str(db), "summary", "--month", "2026-11")
        assert "15.10" in output
        command("--db", str(db), "list", module=True)
        with sqlite3.connect(db) as connection:
            rows = connection.execute(
                "SELECT id, amount_cents FROM expenses ORDER BY id"
            ).fetchall()
            assert rows == [(1, 1500), (3, 10), (4, 20)], rows
            assert (
                connection.execute("SELECT SUM(amount_cents) FROM expenses").fetchone()[
                    0
                ]
                == 1530
            )
        print(
            "PASS: clean wheel, zero runtime dependencies, console/module entry points,"
        )
        print("CRUD across processes, non-reused IDs, filters and exact SQL totals.")
    (qa / "installed-demo.txt").write_text("\n".join(transcript), encoding="utf-8")
    print("Actual sanitized transcript: .qa/installed-demo.txt")


if __name__ == "__main__":
    main()
