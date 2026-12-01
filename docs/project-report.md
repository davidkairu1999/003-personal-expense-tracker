# Project 003/100 — Personal Expense Tracker

Mission date: **2026-12-01**. Overall result: **PASS**. Curriculum status:
**Implemented**. Personal learning remains pending; this project is **not Completed**.
This report is suitable for the Google Docs roadmap, individual project record,
and résumé evidence bank.

## Publication evidence

| Target | Verified evidence |
| --- | --- |
| Application | [Public repository](https://github.com/davidkairu1999/003-personal-expense-tracker), default branch `main` |
| Implementation commit | `bedfa0ac2b3df8044e5a7f3193b8df887776c729` |
| Matching implementation CI | [Successful run 46656930473](https://github.com/davidkairu1999/003-personal-expense-tracker/actions/runs/46656930473) |
| Portfolio commit | `0f1eaab700f032453d8363493a3cf17136f69cd5` |
| Matching portfolio deployment | [Successful run 46657510460](https://github.com/davidkairu1999/davidkairu1999.github.io/actions/runs/46657510460) |
| Live website | [Project 100 portfolio](https://davidkairu1999.github.io/#project100), verified in Chromium after deployment |
| Master index commit | `fd9d33934979fa47d77f3de3e18f7e16f4202873` |
| Remote index | [Verified README](https://github.com/davidkairu1999/project100-index/blob/fd9d33934979fa47d77f3de3e18f7e16f4202873/README.md) |

The implementation commit above identifies the application source and tests
verified by CI. Subsequent commits update evidence and development/build pins;
the application source and tests are unchanged. A report cannot embed its own
commit hash. The repository's Actions history records matching verification runs
for those revisions, and the consolidated delivery message supplies the final SHA.

## Account and workspace safeguards

Repeated read-only preflights verified active GitHub account `davidkairu1999`,
author and committer `David Kairu` with the authorized GitHub noreply email,
physical working directories, independent repository roots and metadata within
the authorized Project100 workspace, actual GitHub owners, public visibility,
all fetch/push URLs, and effective push configuration. All destinations resolved
to the explicitly authorized owner. No global identity or authentication setting
was changed. New Project 003 was initialized independently on `main`; its missing
remote was recorded before creation and its actual owner/remotes checked after.

Portfolio and index publication was serialized. Both shared working trees were
clean before changes and synchronized without discarding work. Projects 001 and
002 retained their original HEADs and working-tree status; their portfolio entries
and learning flags were preserved. No unauthorized repository, GitHub profile repository, ancestor Git metadata,
or Project 004 was modified. No personal financial data was accessed. Staged files were checked for credentials;
no database, virtual environment, or local QA directory was committed.

## Implemented behavior

- Installed `expense` command and `python -m expense_tracker` entry point.
- Required explicit `--db PATH` before every data command; help/version need none.
- Add, list, edit, and delete validated expenses. Delete requires `--yes`; edits
  require at least one field and preserve the ID and creation timestamp.
- Seven normalized categories; optional notes; timezone-aware UTC creation times.
- Month and category filters, including combined filters; newest date then ID
  descending; deterministic and understandable empty output.
- SQL record counts, total spending, and category totals with optional month filter.

## Schema, SQL, and money design

The version-1 SQLite schema uses application ID `0x45585033` and an `expenses`
table with `id INTEGER PRIMARY KEY AUTOINCREMENT`, `amount_cents INTEGER NOT NULL`,
and non-null `category`, `expense_date`, `note`, and `created_at` text fields.
Constraints enforce integer positive bounded cents, supported categories, ISO
text shape, and note length. Python supplies real-calendar and control-character
validation. Date/ID and category/date/ID indexes match the list/filter patterns.
Committed deleted IDs are not reused; IDs are not a count of records.

The service exposes visible `INSERT`, `SELECT`, `UPDATE`, `DELETE`, `WHERE`,
`ORDER BY`, `COUNT`, `SUM`, and `GROUP BY` queries. Every user value is bound to a
placeholder; dynamic fragments and editable column names are code-owned.
Month filters use inclusive first-day/exclusive next-month bounds, including
December rollover and an explicit sentinel for December 9999.

Amounts use bounded decimal text and `Decimal` in a controlled context, then
integer cents. Allowed per-record range: **$0.01–$999,999,999.99**. No binary float,
fractional-cent rounding, NaN, infinity, zero, or negative amount is accepted.
Display uses exactly two decimals. SQL aggregates retain integers and report
SQLite overflow rather than substituting approximate arithmetic.

Database opening rejects symlinks, hard links, nonregular paths, existing sidecars,
WAL headers, corrupt files, foreign application identities, unsupported versions,
and changed schema objects. Integrity checks precede empty-file initialization.
Existing valid reads use read-only connections; summaries use one read snapshot.
Explicit transactions commit successful writes and roll back failures. Connections
close on normal and exceptional paths. No recovery deletes a database.

## Actual verification results

| Check | Result |
| --- | --- |
| Local Python / SQLite | Python 3.12.2 / SQLite 3.46.0 |
| Pinned test tools | pytest 9.0.3, pytest-cov 6.0.0, coverage 7.8.2 |
| Automated suite | **158 passed**, zero skips, zero failures |
| Statements | **325/326 = 99.69%** |
| Branches | **107/110 = 97.27%** |
| Combined coverage | **432/436 = 99.08%** |
| Ruff 0.11.13 | Lint PASS; formatting PASS, 11 Python files |
| Packaging | Source distribution PASS; wheel built from sdist PASS |
| Clean installation | PASS, wheel installed with `--no-index --no-deps`; isolated import verified |
| Runtime dependencies | None outside Python standard library |
| GitHub Actions | Matching Linux/Python 3.12 run passed all checks; logs confirm 158 tests and 99.08% combined coverage |
| Portfolio installation | `npm ci` PASS; audit reported zero vulnerabilities |
| Portfolio code checks | Lint, TypeScript, and build PASS |
| Portfolio tests | **73 unit/component tests**, **20 Chromium E2E tests** passed, including responsive and accessibility checks |

Safety regressions include preservation of unrelated/corrupt databases, existing
read bytes/mtime, rollback, failed connection setup, automatic SQLite rollback,
empty-schema corruption, and WAL rejection without new sidecars. Coverage is an
execution measurement, not proof that every possible defect is absent.

## Actual synthetic terminal demonstration

The installed-wheel script ran separate processes against a disposable database.
It added $12.50 groceries and $45.00 transport, edited expense 1 to $15.00, deleted
expense 2 with confirmation, and added $0.10/$0.20 as IDs 3 and 4. The resulting
stored IDs were **1, 3, 4** and amounts **1500, 10, 20 cents**.

Actual summary output:

```text
Total expenses: 3
Total spent (USD): $15.30
groceries: $15.00
other: $0.30
```

November-only output reported **2 expenses / $15.10**. The combined November/other
filter returned the $0.10 record. Both console and module entry points worked.
The full sanitized command/output transcript is [demo.txt](demo.txt). The portfolio
image is rendered from actual transcript excerpts; it is not an invented UI or a
browser demo of this terminal application.

## Portfolio and master-index verification

The existing `progressUpdates['003']` record now contains Implemented status,
verified source URL, technologies, architecture, decisions, challenges, actual
quality results, dated evidence, and pending learning outcomes. The actual
synthetic demonstration image loads. No fictitious live-demo URL was added.

Post-deployment Chromium verification searched for 003, expanded its record,
confirmed Implemented status, test/coverage evidence, pending learning, image
loading, and unchanged **0/100 Completed** progress. It followed the source link
to the correct GitHub repository, whose response was HTTP 200; no page errors
were observed. The corresponding Actions deployment matched the portfolio commit.

Only the existing Project 003 index row changed from Planned to Implemented with
its verified source link. All 100 original IDs, names, levels, and ordering were
preserved. The remote README was fetched and compared byte-for-byte with the
published local file; the Completed count remains **0/100**.

## Documentation and learning handoff

- [README](../README.md): reproducible setup, usage, schema, tests, and limitations.
- [Architecture](architecture.md): separation of concerns, SQLite vs Project 001
  JSON, SQL choices, schema, transactions, and safety boundaries.
- [Learning guide](learning-guide.md): database concepts, prediction/debugging
  exercises, and technical interview questions.
- [Verification record](verification.md): commands and measured results.

All three learner gates remain **false/pending**: documentationReviewed,
personalWalkthrough, independentChange. Reading documentation during automated
engineering review is not the user's personal documentation review.

Reserved independent challenge: implement **`summary --by-day`** using SQL
`GROUP BY expense_date`; combine with optional month filtering; return daily
totals chronologically; preserve integer cents, empty handling, and default
summary behavior; add focused tests. It is deliberately unimplemented.

## Draft résumé evidence

> Delivered a Python expense-tracking CLI with SQLite persistence, parameterized
> SQL, exact integer-cent arithmetic, and 158 automated tests achieving 99.08%
> combined statement/branch coverage, verified through package builds and GitHub Actions.

This is implementation evidence, not a claim that personal study or independent
mastery is complete. No performance improvement or production-use metric is claimed.

## Development dependency hardening

GitHub reported five advisories in the initial development/build pins. They were
resolved by pinning pytest 9.0.3, setuptools 84.1.0, and wheel 0.46.2 in the relevant
requirements/build configuration. New pytest transitive dependencies are pinned
as well. All 158 tests, the same coverage metrics, Ruff, both builds, and the clean
installed-wheel demonstration passed again after these upgrades. See
[the advisory references and verification details](verification.md#development-dependency-hardening).
The application still has zero external runtime dependencies.

## Limitations and blockers

No remaining mission blocker. Storage is plaintext; backups are manual. The tool
assumes a private local directory and a single operator, with SQLite's normal
locks but no advanced concurrent-write coordination or hostile path-race defense.
Only DELETE journal mode is supported; sidecars and WAL databases require manual
inspection outside this tool. No automatic migration, backup, recovery, income,
budgeting, banking integration, currency conversion, recurrence, or web interface
is provided. Large aggregate sums can overflow SQLite's signed integer capacity
and return an error. Personal review and the independent challenge remain pending.
