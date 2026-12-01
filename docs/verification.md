# Verification record

Verification date: 2026-12-01 (mission date). All records used for development,
tests, and demonstrations are synthetic. No financial accounts were accessed.

## Observed local results

- Python 3.12.2; SQLite 3.46.0.
- Ruff 0.11.13 lint: PASS; formatting: PASS (11 Python files).
- Pytest 9.0.3: **158 passed**, zero failures, zero skips.
- Statement coverage: **325/326 (99.69%)**.
- Branch coverage: **107/110 (97.27%)**.
- Combined statement/branch coverage: **99.08%** (432/436).
- Source distribution: PASS; wheel built from that distribution: PASS.
- Clean wheel installation: PASS; console and module commands verified.
- Exact synthetic aggregate: 10 + 20 = 30 cents; complete demo total 1530 cents.
- Database path safety includes rejecting WAL-format headers before SQLite can
  create auxiliary files. Empty, expense, and unrelated WAL fixtures retain their
  original bytes and directory entries.

The initial test run exposed an incorrect expected package version in a test;
that expectation was corrected. Review also hardened connection setup cleanup,
automatic-rollback error preservation, Decimal context independence, read snapshot
rollback, rejection of WAL databases before opening, and integrity validation of empty-schema
databases before initialization. The final results above
include the resulting regression tests.

Implementation commit `bedfa0ac2b3df8044e5a7f3193b8df887776c729` is published.
[Matching GitHub Actions run 46656930473](https://github.com/davidkairu1999/003-personal-expense-tracker/actions/runs/46656930473)
completed successfully on Linux/Python 3.12. Its logs confirm 158 tests and 99.08%
combined coverage; lint, formatting, builds, and clean-wheel verification passed.
See [the consolidated report](project-report.md) for portfolio/index evidence.

## Reproduce locally

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pytest --cov=expense_tracker --cov-branch --cov-report=term-missing --cov-report=json --cov-report=xml
.venv/bin/python -m build --no-isolation
.venv/bin/python scripts/verify_installed.py
```

The installed verification script creates a disposable virtual environment under
`.qa`, installs only the built wheel with `--no-index --no-deps`, removes
`PYTHONPATH`, and runs outside the source tree. It verifies package import location,
zero declared runtime dependencies, both entry points, CRUD across processes,
non-reused committed IDs, filters, and exact SQL totals. It saves the actual
sanitized transcript at `.qa/installed-demo.txt`; the release copy is `demo.txt`.

The wheel is built from the source distribution, exercising that distribution's
completeness. GitHub Actions runs the same quality/build/installed checks on Linux
with Python 3.12. Tests use temporary SQLite databases; no database is committed.

## Scope of the checks

Assertions cover CRUD, ID and timestamp preservation, deletion confirmation,
exact cents, invalid amounts/categories/IDs/notes/dates, leap years, monthly
boundaries including December and year 9999, combined filters, deterministic
ordering, aggregate totals and empty states, SQL-like note text, schema constraints,
transaction rollback, safe initialization, read-only connection enforcement,
byte/mtime preservation on reads and rejected unrelated databases, corrupt and
unsupported databases, symlink components/sidecars, hard links, FIFO/directory
paths, argument parsing, exit codes, and subprocess persistence.

Coverage measures exercised statements and branches, not the absence of every
possible defect. The implementation assumes a private local directory and does
not claim resistance to hostile filesystem races or advanced writer coordination.

## Development dependency hardening

GitHub's post-publication dependency scan identified five advisories in three
initial development/build dependencies. The pins were updated as follows:

| Package | Initial pin | Patched pin |
| --- | --- | --- |
| pytest | 8.3.5 | 9.0.3 |
| setuptools | 75.8.2 | 84.1.0 |
| wheel | 0.45.1 | 0.46.2 |

The patched thresholds are documented in the
[pytest tmpdir advisory](https://github.com/advisories/GHSA-6w46-j5rx-g56g),
[setuptools namespace advisory](https://github.com/advisories/GHSA-xmj3-9gf7-h52w),
[setuptools manifest advisory](https://github.com/advisories/GHSA-h35f-9h28-mq5c),
[setuptools download advisory](https://github.com/advisories/GHSA-5rjg-fvgr-3xxf), and
[wheel unpack advisory](https://github.com/advisories/GHSA-8rrh-rw8j-w5fx).
Build-system pins match the development requirements. Pygments 2.21.0 and the
Windows-only colorama 0.4.6 dependency are pinned for the updated pytest resolver.

After upgrading the project-local environment, `pip check`, Ruff lint/format,
all 158 tests, the unchanged 99.08% combined coverage, the source/wheel builds,
and clean installed-wheel verification passed again. No application source or
test behavior changed. These are development/build dependencies; runtime
requirements remain empty.
