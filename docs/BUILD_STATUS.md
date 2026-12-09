# Build status

## Stage 5 complete — Explainable detection

Branch `feature/full-platform-v1`. The workspace contained the frontend and changes from earlier stages when Stage 5 began. The shared detector still counts one outcome per identity per eligible run. The classification threshold defaults to ten recorded observations including skips. The inconsistency score, original evidence array and legacy CLI/quarantine snapshot contract are preserved.

The project API now exposes the observed failure rate, 95% Wilson bounds, scored and skipped counts, ordered observations, transitions, failure streaks, recent and historical samples, duration summaries and supported environment comparisons. The dashboard, analytics page and test detail display per-identity evidence. The duration chart requires two comparable windows with five valid durations each. XML imports use receipt time. Legacy observations use execution time. Scoring and display rules, including the reasons to withhold comparisons, are in [Detection methods](DETECTION_METHODS.md). Endpoint shapes and PowerShell requests are in the [README](../README.md#stage-5--detection-api).

Implementation spans `flakiness_detector.py`, `backend/app/indicators.py`, `reports.py`, `main.py`, and the frontend's `Detection.tsx`, overview, records, shared timestamp formatter, types and styles. The browser run also exposed a misencoded import receipt separator in `WorkspaceDialogs.tsx`, corrected during verification. The indicators are recomputed on reads. Stage 5 requires no database migration, new dependencies, environment variables or trained model.

### Verification

Backend commands ran at the repository root. The npm commands ran in `frontend` with the existing installation. Backend and browser integration tests used disposable databases.

| Exact command | Actual result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests --tb=short` | **46 passed in 16.60 s**. New cases in `test_detection.py` cover balanced, imbalanced, one-sided, empty and skipped histories, threshold boundaries, six Wilson reference values, UTC ordering and ties, transitions and streaks, unavailable comparisons, duration filtering and matched environments. `test_platform.py` checks the three API representations, project isolation, an ERROR in a repeated case, raw statuses, legacy snapshot compatibility, and migration of explicitly recorded environments. |
| `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` | **3 passed in 0.09 s**. Default calculator discovery. |
| `npm.cmd test` | **7 passed in 15.88 s**. Includes the empty dashboard, skipped-only analytics, missing interval and duration chart, valid window samples and median change, and the existing review flow. |
| `npm.cmd run lint` | Exit 0. |
| `npm.cmd run build` | TypeScript passed. Vite transformed 2,607 modules and built the final production assets in 10.03 s. |
| `npm.cmd run test:browser` | Exit 0 in headless Edge with the production build and loopback API. Imported ten XMLs in two batches. Verified eight failures, 80% observed failure rate, 20% inconsistency, 49.0–94.3% interval, an eight-failure streak, timeline, recent 5/5 versus earlier 3/5 failures, and a one-second median increase with a rendered chart. Reviewed quarantine/restoration, dashboard and analytics navigation, theme and three viewport widths. |
| `Get-FileHash result_history.json,quarantine.json` | Both SHA-256 hashes matched their values before Stage 5. |
| `git diff --check` | Exit 0 for tracked changes. Git reported Windows line-ending conversion warnings. |

The first sandboxed Vite and Vitest launches encountered `spawn EPERM`. Both completed with approved local process access. The initial browser run stopped at the receipt separator and passed after the correction. Verification was local to Windows. Report-level deduplication, project-scoped identity collisions, receipt timing and incomplete environment metadata limit what can be inferred. Stage 5 ends here. No deployment, hardening, commit or push was performed.

## Stage 3 complete — Evidence-based quarantine, monitoring and recovery

Branch `feature/full-platform-v1`. Added `backend/app/quarantine.py`, `backend/tests/test_quarantine.py`, models in `backend/app/models.py`, router registration in `backend/app/main.py`, legacy adoption coverage in `backend/tests/test_platform.py`, and updated the README and this handoff.

SQLite startup adds `quarantine_entries` and `quarantine_events`. A partial unique index permits one active entry per project and identity. Each event retains its reason, local actor, timestamp, evidence counts, score, original case diagnostics and references, and repository IDs found through GitHub report provenance. Each project has list, add, detail, restore, recovery and legacy-snapshot routes. Active and restored entries are both available through the audit listing. No environment variables are required for local quarantine.

The default recovery window is ten new consecutive passing observations since the decision, configurable from two to one hundred. Recovery recomputes on read. The comparison uses ingestion order, and a skip, error, failure or incomplete observation interrupts the streak. Imported runs can span environments and revisions. Restoration requires explicit confirmation regardless of the recommendation. The README includes exact PowerShell requests. The legacy JSON CLI continues operating independently. Stage 1 migration archives snapshots, and confirmed adoption starts a new monitoring window while retaining legacy evidence.

| Verification command | Actual outcome |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests --tb=short` | 24 passed in 19.76 s. Includes real loopback lifecycle and recovery requests, two isolated projects, preserved result history, failed/insufficient/recommended outcomes, legacy adoption and CLI smoke coverage. |
| `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` | 3 passed in 0.09 s. |
| `Get-FileHash result_history.json,quarantine.json` | Both SHA-256 hashes match Stage 0. |

Tests used disposable databases. Live data migration and live quarantine actions remain manual. No commits or pushes. Next stage is **Stage 4**, upon receipt of its prompt.

## Stage 2 complete — GitHub Actions integration

Branch `feature/full-platform-v1`. Added `backend/app/github_client.py`, `github_archive.py`, `github_sync.py`, `github_routes.py`, `backend/tests/test_github.py`, and `.env.example`. Extended the existing database dependencies, models, main router, and import service. Updated the runtime/test requirements, ignore rules, README and build status. Existing workflows are preserved.

SQLite adds account ciphertext, repository associations, report provenance and completed-artifact tables. The backend verifies a PAT via GitHub's user endpoint and stores Fernet ciphertext. An existing persistent `FLAKEGUARD_FERNET_KEY` is required for PAT use. Public mode needs no key. `FLAKEGUARD_DATA_DIR` retains its previous meaning. Access requires Metadata read and Actions read where applicable. See the README's Stage 2 endpoint table, optional external workflow and setup commands.

Repository IDs scope run and artifact checks. The backend streams bounded downloads, validates storage redirects, and checks ZIP paths, sizes and entry types before reading XML in memory. Stage 1 deduplication protects report counts. Removing links or disconnecting an account retains report sources and results. Pagination and per-request sync limits are documented in the README.

| Verification command | Actual outcome |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests --tb=short` | Stage 2 baseline had 22 passed in 10.84 s. Outbound HTTP was mocked. |
| `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` | 3 passed in 0.03 s. |
| `.\.venv\Scripts\python.exe -m pip check` | No broken requirements found. |

A live anonymous GET to `/repos/kartik4459/FlakeGuard` through the backend HTTP client encountered GitHub's rate limit (mapped to HTTP 429). Live repository listing, signed artifact download and private PAT access remain unverified. Test fixtures verified these paths locally. The next stage after this handoff was Stage 3.

## Stage 1 complete — Phase 7 backend and external JUnit import

**Branch** `feature/full-platform-v1`. The starting changes were the Stage 0 README edit and planning documents. The checkpoint is `backup/pre-phase-7-12`.

### Implementation and schema

- Created `backend/app/database.py`, `models.py`, `schemas.py`, `main.py`, `reports.py`, and `migration.py`. Created `backend/cli.py`, `backend/requirements.txt`, `backend/requirements-test.txt`, and `backend/tests/test_platform.py`.
- Modified `junit_parser.py` for producer variations, separate error outcomes, and additional diagnostics. Extracted in-memory validation from the existing loaders in `run_repeated_tests.py` and `quarantine_manager.py`. Added explicit eligibility for unknown process exit codes to `flakiness_detector.py` for externally supplied XML. The original CLI keeps its existing eligibility rule.
- Updated `.gitignore`, `pytest.ini`, `README.md`, and this handoff. Backend tests use explicit discovery so the existing calculator workflow can run with its original pytest-only installation.
- FastAPI provides health, project creation/list/detail, multipart import, report receipts, runs with case details, and project analysis. Pydantic validates inputs and serializes public fields. SQLAlchemy opens a session per request. Startup creates missing tables and shutdown disposes connections. The server's local launch command binds to `127.0.0.1`.
- SQLite tables are `projects`, `reports`, `runs`, `results`, and `legacy_quarantine`. A project's receipt hash is unique, each XML receipt has one run, and each result has a run foreign key. Legacy IDs are unique per project. Quarantine snapshots retain their original decision data and supporting observations.
- Each XML file is an independent transaction. The project analysis adapter supplies scoped results to the shared detector. An XML error keeps its own status and contributes one failure to scoring. Unknown pytest exit codes remain null. Unnamed cases are retained as evidence and excluded from identity-based analysis.
- Configuration requires no environment variables. Optional `FLAKEGUARD_DATA_DIR` selects the SQLite and backup directory. The default is the ignored repository-local `.flakeguard/`.

### Migration status and limits

The explicit command takes a destination project ID and source folder, backs up the available JSON files, verifies the copied bytes, and imports from those snapshots. Run IDs and payload fingerprints distinguish repeat imports from conflicting data. Verified XML receipts can be shared by legacy migration and external import. Quarantine evidence is checked against its supporting runs using the same detector. A database transaction protects the snapshot import. Per-record savepoints isolate individual invalid rows.

Verification used disposable databases and deterministic fixtures. The live history was inspected read-only. It contains 70 runs, 100 results, and one quarantine entry. Its two Stage 0 SHA-256 hashes still match. No production database was initialized. The historical JSON continues to serve the original CLI.

Before migrating live evidence, the operator must identify its owning project and make the original `junit_reports/` available where possible. A JSON-only record cannot establish a report-byte fingerprint. Reports store a receipt and extracted fields. Raw XML retention remains the caller's responsibility. Analysis currently loads one project's history into memory. Multi-host deployment and authentication are outside this stage.

### Verification commands

Run commands from the repository root with the existing Windows virtual environment.

Final counts were **13 passed in 9.60 s** for the backend suite and **3 passed in 0.03 s** for default discovery. Both exited 0 with zero failures, errors, or skips.

| Command | Outcome |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` | Default discovery collected and passed the three calculator tests. |
| `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests --tb=short` | Exercised all eight endpoints over real loopback HTTP, file and batch imports, both XML roots, namespaces, error details, missing fields, invalid inputs, concurrent duplicate submissions, project isolation, scoring, and restart persistence. Tested migration backup, retry, conflicts, rollback, both JSON/XML import orders, and an actual legacy calculator run in a disposable workspace. |
| `.\.venv\Scripts\python.exe flakeguard.py run --help` | Printed existing runner usage. |
| `.\.venv\Scripts\python.exe flakeguard.py history --test stage1-smoke` | Printed `No matching execution history.` |
| `.\.venv\Scripts\python.exe flakeguard.py analyze` | Six test identities, including the existing quarantined candidate at 29 passes, 21 failures, score 42.0%. |
| `.\.venv\Scripts\python.exe flakeguard.py quarantine list` | One existing entry, with 29 passes and 21 failures in its evidence. |
| `.\.venv\Scripts\python.exe analyze_report.py` | Existing report contained 3 passes, 0 failed, 0 skipped, total recorded time 0.003 s. |
| `.\.venv\Scripts\python.exe -m backend.cli --help` | Listed the platform import and migration commands. |
| `.\.venv\Scripts\python.exe -m pip check` | No broken requirements found. |

Verified locally using Python 3.13.5, pytest 9.2.0, FastAPI 0.165.1, SQLAlchemy 2.1.9, Pydantic 2.14.4, Uvicorn 0.55.0, python-multipart 0.0.34, and httpx 0.28.1. The sandbox initially blocked dependency downloads. The first backend test attempt had seven fixture setup errors because Windows denied access to pytest's temporary directory. Installation and testing succeeded with approved access. CI on Ubuntu/Python 3.12 and migration of live data remain untested.

**Next stage** is **Stage 2 — GitHub integration**, after the user supplies that prompt.

## Stage 0 complete — Repository safety check, baseline audit, and build plan

The repository root reported by `git rev-parse --show-toplevel` was `C:/Users/Kartikey Yadav/FlakeGuard`. `git branch --show-current` returned `feature/full-platform-v1`. `git status --short` was initially empty. `git branch --list backup/pre-phase-7-12` confirmed the local checkpoint. `git remote -v` reported `https://github.com/kartik4459/FlakeGuard.git` for `origin` fetch and push. These checks used local Git metadata.

## Inventory and compatibility

- The root contains the calculator, intentional flaky example, their tests, the direct experiment, JUnit parser and analyzer, repeated runner, detector, quarantine manager, and CLI. All expected source files were present. `.github/workflows/tests.yml` is the sole workflow observed. No dependency manifest, package lockfile, or Python version pin file was found. The workflow specifies Ubuntu and Python 3.12 and installs pytest without a version pin.
- Local ignored artifacts include `.venv`, Python and pytest caches, `report.xml`, `junit_reports/`, `result_history.json`, and `quarantine.json`. The audit found 70 saved XML reports in `junit_reports/`. History includes observations linked to a temporary verification fixture whose source is absent from the current tree.
- `result_history.json` contains 70 runs and 100 test results. Run fields are `run_id`, `execution`, `target`, `timestamp`, `pytest_exit_code`, `report`, and `tests`. Case fields are `identity`, `name`, `status`, `duration`, `failure_message`, and `error_message`. The loader validates run IDs, timestamps, statuses, and data types. Durations may be absent through JSON `null`. The global history has project-relative identities and no explicit repository or revision key.
- `quarantine.json` contains one entry with `test`, `reason`, `timestamp`, `minimum_runs`, and `evidence`. The evidence includes an analysis snapshot and observation rows with run IDs and statuses. Existing quarantine behavior labels tests for review, while execution and failure reporting continue.
- The JUnit parser accepts `testsuite` and `testsuites` roots. It retains failure and error diagnostics separately and groups both as failed outcomes. The runner requests xUnit 1 for source paths, records pytest exits and reports, and uses relative artifact paths. The detector counts one observation per identity per normal pytest invocation, gives failure precedence, and uses a ten-observation default threshold. Skips contribute to the threshold and are excluded from the score. Incomplete executions remain visible in history when a report was readable.

## Verification

| Exact PowerShell command | Observed result |
| --- | --- |
| `.\.venv\Scripts\python.exe --version` | Python 3.13.5 |
| `.\.venv\Scripts\python.exe -m pytest --version` | pytest 9.2.0 |
| `.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -v` | Exit 0. Three collected, 3 passed, 0 failed, 0 errors, 0 skipped in 0.15 s. |
| `.\.venv\Scripts\python.exe analyze_report.py` | Read existing `report.xml` and printed 3 passed, 0 failed including errors, 0 skipped, and 0.003 s of recorded case time. |
| `.\.venv\Scripts\python.exe flakeguard.py analyze` | Printed three consistently passing calculator identities, one historical consistently failing fixture, one skipped-only fixture, and one quarantined candidate with 29 passes, 21 failures, and a 42.0% score. |
| `.\.venv\Scripts\python.exe flakeguard.py quarantine list` | Printed one existing entry with 29 passes, 21 failures, and 0 skips in its evidence. |
| `Get-FileHash -Algorithm SHA256 -LiteralPath result_history.json,quarantine.json` | Both hashes matched the pre-edit audit. |
| `git diff --check` | Exit 0. |

`pytest.ini` excludes `test_flaky_example.py` from default discovery. The baseline used that default selection and disabled local cache writes. It issued no test failures. The XML and CLI commands inspected existing data. The randomized experiment, quarantine writes, CI on Ubuntu/Python 3.12, and future platform features were outside this verification.

## Handoff

- Files modified or created are `README.md`, `docs/BUILD_STATUS.md`, `docs/ARCHITECTURE.md`, and `docs/ARCHITECTURE_DECISIONS.md`.
- Architecture proposes FastAPI and Pydantic around existing parser and detector functions, with a SQLAlchemy/SQLite database for the platform. The CLI continues using its local JSON files. See [Architecture](ARCHITECTURE.md) and [Architecture decisions](ARCHITECTURE_DECISIONS.md).
- Database and schema changes for Stage 0 are none. Both historical JSON files retained their original contents. Required environment variables for Stage 0 are none.
- Known limitations include a local Windows/Python 3.13 baseline versus CI on Ubuntu/Python 3.12, incomplete provenance in legacy records, and JUnit identity differences when source paths are absent. No platform dependencies have been installed or verified.
- Manual checks pending before integration include confirming the repository scope for legacy data and running the same stable suite on CI's Python and OS. Verify the migration on copies before importing live history.
- Next stage is **Stage 1**, when the user supplies its prompt. The proposed focus is the local backend foundation. The Stage 1 prompt governs its exact scope.
