# FlakeGuard Part 1

This exercise adds three product prices and uses three automated tests to check the result. GitHub Actions runs the same tests when you push code or open or update a pull request.

## Run the tests locally

From the project folder, use Python 3.12 to match GitHub Actions. Create a virtual environment with `python -m venv .venv` if you need one. A virtual environment keeps pytest and its dependencies local to this project.

In Windows PowerShell, run these commands using the virtual environment's Python directly.

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -v --junit-xml=report.xml
```

On macOS or Linux, use `.venv/bin/python` in place of `.\.venv\Scripts\python.exe`.

`-v` shows each test by name. `--junit-xml=report.xml` saves a report in the project folder with test names, timings, result counts, and details for any failures.

## Project files

- `calculator.py` defines `calculate_total`, which returns the sum of three prices.
- `test_calculator.py` uses `assert` to check that each call returns the expected total. pytest finds and runs all three test functions.
- `.github/workflows/tests.yml` tells GitHub Actions to start an Ubuntu runner, download the code, set up Python 3.12, install pytest, run the tests, and save the report as a downloadable artifact named `junit-report`.
- `.gitignore` tells Git to skip local files such as the virtual environment, Python caches, and the generated report.
- `README.md` explains the exercise and how to run it.

## Part 2 — Flaky test simulation

A flaky test can pass on one run and fail on another even when the code and test are unchanged. Nondeterministic behaviour means repeated executions with the same inputs can produce different outcomes.

`flaky_example.py` simulates an unreliable operation with `random.choice([True, False])`. Each call selects one element from the list at random. Both values are equally likely, and a value can be selected again on the next call. `test_flaky_example.py` expects `True`, so pytest reports a normal assertion failure whenever the operation returns `False`.

From the project folder in PowerShell, use the same virtual environment as in Part 1.

```powershell
.\.venv\Scripts\python.exe -m pytest -v test_calculator.py
.\.venv\Scripts\python.exe -m pytest -v test_flaky_example.py
.\.venv\Scripts\python.exe run_flaky_experiment.py
```

Run the second command several times to see how the same assertion can pass or fail. `pytest.ini` excludes the simulation file from automatic collection, so the existing GitHub Actions command still runs the three calculator tests. Giving pytest the simulation file explicitly runs the flaky test on demand. Later, pytest markers or separate test directories could let us select whole groups of tests.

`run_flaky_experiment.py` calls the operation directly 20 times. It prints PASS for `True` and FAIL for `False`, then divides the number of failures by the total and multiplies by 100. For example, 8 failures out of 20 executions gives 40%. This percentage describes that batch. It can vary, and any batch can contain only passes or only failures.

This exercise deliberately introduces randomness at a known point. Real flaky tests can depend on factors such as timing, shared state, test order, or external services. The experiment counts outcomes for this one simulated operation. A detector would need to compare actual test results across multiple runs.

## Part 3 — JUnit XML Result Collection & Parsing

JUnit XML is a format test runners use to save results as structured data. A program can read test names, outcomes, timings, and diagnostic messages from the report without scraping terminal output. The existing GitHub Actions workflow already saves a JUnit XML report as an artifact.

From the project folder in PowerShell, generate a stable report and analyze it with the same virtual environment as in Part 1.

```powershell
.\.venv\Scripts\python.exe -m pytest -v test_calculator.py --junit-xml=report.xml
.\.venv\Scripts\python.exe analyze_report.py
```

The analyzer reads `report.xml` by default. Pass a path as an argument to read a different report, for example `.\.venv\Scripts\python.exe analyze_report.py path\to\report.xml`.

`junit_parser.py` uses Python's built-in `xml.etree.ElementTree` to read the report as a tree. A `<testsuites>` wrapper can contain multiple `<testsuite>` groups, and a report can also start with `<testsuite>`. Each `<testcase>` entry describes one reported result. The parser reads its `name`, uses `classname` or `file` for the source when available, and reads `time` in seconds when present and valid.

A `<failure>` records a test failure, an `<error>` records an execution problem such as failed setup, and a `<skipped>` records a skipped test. Failures and errors both count as `FAILED` in the summary, with separate diagnostic labels. A case without any of these elements is `PASSED`. For failure and error details, the parser uses the `message` attribute or falls back to text inside the element.

`analyze_report.py` lists each result and counts the cases by status. Total recorded test time is the sum of available per-case durations, and the summary shows how many cases supplied a time. Suite wall-clock time can include additional overhead. A missing or malformed report produces a readable terminal error and a nonzero exit code.

Part 3 turns one report into individual test records and a run summary. Those records provide the test identities and outcomes needed to compare runs later.

## Parts 4–6 — Repeated execution, flakiness scoring, and quarantine

Run these commands from the project folder in PowerShell. Use a test file to repeat the entire file, or a pytest node ID to repeat a single test.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python flakeguard.py run --target test_calculator.py --runs 10
& $python flakeguard.py run --target 'test_flaky_example.py::test_unreliable_operation_returns_success' --runs 20
& $python flakeguard.py history
& $python flakeguard.py analyze
& $python flakeguard.py analyze --min-runs 25
```

`run_repeated_tests.py` launches pytest using the current Python interpreter once per execution. It asks pytest for xUnit 1 XML so the report includes source file paths. Each batch gets a new folder under `junit_reports/`, and each execution writes its own XML file. The runner reuses `junit_parser.py` and keeps pytest's output visible. It saves failures from pytest exit code `1` and continues. A report that is missing, empty, or invalid is reported as an incomplete execution. Cases from a readable report with an abnormal pytest exit remain available in history and are excluded from detection. The `run` command exits `0` for completed batches without failures, `1` if it recorded failures, or `2` if an execution was incomplete.

`result_history.json` accumulates execution records. Each has a unique run ID, execution number within the batch, UTC timestamp, target, pytest exit code, report path, and individual results. Each result has a test identity, status (`PASS`, `FAIL`, or `SKIPPED`), duration in seconds when available, and failure or error details when present. A missing or blank history starts empty. Invalid JSON or malformed records stop analysis. Updates write a complete replacement under a short-lived writer lock so earlier results are preserved. If a process is forcibly stopped while writing and leaves a `.json.lock` file, remove that lock only after checking that no writer is active.

`flakiness_detector.py` groups outcomes by test identity (`file::test`, with class and parameter information where present). Multiple entries for the same test in one run count once, with failure taking precedence. By default a candidate needs at least 10 recorded executions and both a pass and a failure. Skips count toward recorded executions and are listed separately. The analyzer also identifies insufficient history, consistently passing, consistently failing, and skipped-only tests.

**Inconsistency score** = `min(passes, failures) / (passes + failures) × 100`. For 10 passes and 0 failures the score is 0%, for 8 passes and 2 failures it is 20%, and for 5 of each it is 50%. Skips do not contribute to the score, and a skipped-only score is unavailable. The failure percentage among scored executions uses `failures / (passes + failures) × 100`. For 2 passes and 8 failures, that is 80%, while the inconsistency score is 20%.

An illustrative analysis entry looks like this. Your counts will vary.

```text
test_flaky_example.py::test_unreliable_operation_returns_success: FLAKY CANDIDATE
  10 executions: 8 pass, 2 fail, 0 skipped
  Inconsistency score: 20.0% (10 scored)
```

Use the identity printed by `analyze` when filtering history or managing quarantine. Once it is listed as a candidate, you can record it with an explicit reason and `--confirm`. If you used a custom threshold, pass the same `--min-runs` to `quarantine add`.

```powershell
$test = 'test_flaky_example.py::test_unreliable_operation_returns_success'
& $python flakeguard.py history --test $test
& $python flakeguard.py quarantine add --test $test --reason 'Mixed results during local investigation' --confirm
& $python flakeguard.py quarantine list
& $python flakeguard.py analyze
& $python flakeguard.py quarantine remove --test $test
```

`quarantine_manager.py` stores the reason, date, threshold, counts, and supporting run IDs in `quarantine.json`. Quarantine is a label for review. The runner still executes quarantined tests, reports their failures, and saves their XML. The registry, history, and XML reports are local and ignored by Git. The stable CI workflow still runs its original calculator suite.

The score measures the balance of observed passes and failures. It gives neither a probability of future failure nor proof of flakiness. Compare results from the same code revision and a comparable environment. This local history can also span code or environment changes, which can account for mixed outcomes. The Part 2 random simulation is educational. Real causes can include timing, shared state, test ordering, or external dependencies.

## Platform build status

Stage 0 completed the repository audit and verified the stable calculator suite. The build handoff records the exact checks and the next stage. [Build status](docs/BUILD_STATUS.md)

The local-first design explains how the platform will reuse the CLI's parser and detector and import existing evidence into SQLite. [Architecture](docs/ARCHITECTURE.md) · [Architecture decisions](docs/ARCHITECTURE_DECISIONS.md)

## Stage 1 — Import external JUnit reports by project

The local API gives each project its own reports, runs, and analysis. A report receipt records the original upload's filename, SHA-256 fingerprint, project, and import time. Each uploaded XML document represents one run, even when it contains several suites. Its individual results point back to that run. Keep the original XML files if you need the full source documents.

### Start the API

From the repository root in PowerShell, use the project's virtual environment.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r backend/requirements.txt
& $python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` for interactive requests. Startup creates missing tables in `.flakeguard/platform.sqlite3` and reopens existing data on restart. This directory is ignored by Git. Set the optional `FLAKEGUARD_DATA_DIR` environment variable to choose another directory. Use the same setting for the server and platform commands. This Stage 1 service is intended for local use on loopback.

### Create a project and import reports

In a second PowerShell window, run these commands from the repository root. Use paths to reports you want to import.

```powershell
$api = 'http://127.0.0.1:8000/api'
Invoke-RestMethod "$api/health"
$body = @{ name = (Read-Host 'Project name') } | ConvertTo-Json
$project = Invoke-RestMethod "$api/projects" -Method Post -ContentType 'application/json' -Body $body
$projectApi = "$api/projects/$($project.id)"
$report = Read-Host 'Path to JUnit XML'
curl.exe -sS -F "files=@$report" "$projectApi/reports/import"
Invoke-RestMethod "$projectApi/reports"
Invoke-RestMethod "$projectApi/runs" | ConvertTo-Json -Depth 8
Invoke-RestMethod "$projectApi/analysis?min_runs=10" | ConvertTo-Json -Depth 8
```

For a batch, repeat `-F "files=@..."` in one request. Inspect each item in the response. `imported` includes a receipt ID, `duplicate` identifies the existing receipt, and `invalid` includes a reason. Each valid file commits independently. A project can import another file with identical test outcomes whenever its bytes differ. The same bytes can also belong to different projects. The file size limit is 10 MiB.

`GET /api/projects` lists projects, and `GET /api/projects/{project_id}` reads one. Projects, reports, and runs accept `offset` and `limit` (default 50, maximum 100). Runs include individual statuses, durations, source identifiers, and available failure/error diagnostics. Imported runs use receipt time as their timestamp. Their process exit code is unknown.

The shared parser handles single suites, suite collections, namespaces, and common status attributes. It preserves separate `PASSED`, `FAILED`, `ERROR`, and `SKIPPED` outcomes in SQLite. Unnamed cases appear in runs with a null identity and are excluded from analysis. Missing or invalid durations appear as null. Reports with unsupported roots, unrecognized status-only outcomes, document type declarations, or zero test cases return an import error.

Analysis uses the existing detector on the selected project's data. Errors contribute to its failure count. Skipped outcomes count toward the minimum number of executions and are excluded from the score denominator. Class and file information help build an identity. Two cases with the same name and no distinguishing source information can still coincide within a project. Review producer naming before comparing reports from different tools.

### Platform CLI and legacy migration

The original `flakeguard.py run/history/analyze/quarantine` commands continue using the Phase 1–6 JSON files. Platform commands use SQLite and require an explicit project ID. You can import local XML files without running the server once the project exists.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m backend.cli import --project-id $project.id $report
# Supply additional file paths after the first for a batch.
# Run this only when the selected project owns the source history.
& $python -m backend.cli migrate --project-id $project.id --source .
```

Migration first backs up the available `result_history.json` and `quarantine.json` in a unique `backups/` subdirectory of the application data directory, with SHA-256 checksums. It reads those copies, checks the originals again before commit, and reports migrated, skipped, and invalid records for each source. A structurally unreadable file aborts the transaction. An invalid individual record is identified by its position while valid records can commit. Existing run IDs with changed data are reported as conflicts. Rerunning the command on an identical snapshot adds zero records.

When a referenced XML exists under the source's `junit_reports/`, migration checks its cases against JSON and links the matching receipt. This prevents a matching upload from counting twice in either import order. The `unlinked_runs` count identifies JSON-only executions. Their original report bytes are unavailable for duplicate matching. Supply the original report tree on the first migration if later uploads may overlap. Historical cases and their diagnostics remain available when the XML is missing. Migrated quarantine entries are evidence snapshots, and have no effect on execution or test status.

### Run the tests

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r backend/requirements-test.txt
& $python -m pytest -q -p no:cacheprovider
& $python -m pytest -q -p no:cacheprovider backend/tests --tb=short
```

Default discovery runs the original stable suite. The explicit backend suite starts temporary loopback servers and uses disposable SQLite databases and deterministic XML fixtures.

## Stage 2 — GitHub Actions reports

Install `backend/requirements.txt` and launch the localhost API as in Stage 1. Public access works where GitHub permits anonymous requests. For authenticated access, create a fine-grained PAT in GitHub Settings → Developer settings → Personal access tokens. Select the intended owner and repositories, an expiry, Metadata read and Actions read permissions. [GitHub token setup](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) · [Artifact permissions](https://docs.github.com/en/rest/actions/artifacts)

For PAT storage, configure one persistent `FLAKEGUARD_FERNET_KEY` in the backend process environment. Keep that key in your local secrets store across restarts. To provision a new key once on Windows, run the following before launching the server, only if you have no key for this installation.

```powershell
$key = & .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
[Environment]::SetEnvironmentVariable('FLAKEGUARD_FERNET_KEY', $key, 'User')
$env:FLAKEGUARD_FERNET_KEY = $key
Remove-Variable key
```

The backend reads the process environment. `.env.example` lists placeholders. To connect with a token, use a hidden prompt on the local machine. The command sends the credential in an authorization header directly to the loopback backend.

```powershell
& .\.venv\Scripts\python.exe -c "import getpass,httpx; r=httpx.post('http://127.0.0.1:8000/api/github/connect',headers={'Authorization':'Bearer '+getpass.getpass('GitHub PAT: ')},trust_env=False); print(r.status_code)"
```

Under `/api/github`, the API supports these operations.

| Method and route | Operation |
| --- | --- |
| POST /connect, GET /status, DELETE /disconnect | Connect without a header for public mode, or verify a bearer PAT at GitHub's authenticated-user endpoint. Read local status or remove saved credentials and links. |
| GET /repositories | Browse public search or authenticated repositories. Use `page`, `per_page`, and `q`. Authenticated filtering applies to each upstream page. Check `has_more`. |
| POST /repositories/connect | Submit numeric `repository_id` and `project_id` in JSON. |
| DELETE /repositories/{repository_id} | Unlink the repository while retaining receipts, results and historical sources. |
| GET /repositories/{repository_id}/runs | Refresh repository metadata and fetch a live page of runs. |
| GET /repositories/{repository_id}/runs/{run_id}/artifacts | List the selected run's artifacts and expiration details. |
| POST /repositories/{repository_id}/runs/{run_id}/sync | Inspect that run's artifact archives and import their XML files. |
| POST /repositories/{repository_id}/sync | Sync latest runs, with `limit` defaulting to 3 and capped at 10. |
| GET /projects/{project_id}/sources | Trace each report receipt and hash to its repository, workflow, branch, commit, artifact and ZIP member. |

Sync is manual. Responses classify artifacts as imported, duplicate, invalid or failed, with per-file results for inspected XML. Signed storage redirects receive no bearer header. Inspection runs in memory with a 16 MiB compressed limit, 32 MiB expanded limit, 200 entries and up to 10 MiB per XML. A run sync handles up to 250 artifacts. Fully imported artifacts are remembered and Stage 1 still checks report hashes on retries.

The external repository must upload JUnit XML to make results available. These optional steps belong after Python and pytest setup in that repository. The second step also runs after test failures.

```yaml
- run: python -m pytest --junit-xml=report.xml
- uses: actions/upload-artifact@v4
  if: always()
  with:
    name: junit-report
    path: report.xml
```

## Stage 3 — Quarantine and recovery

Quarantining a candidate records a review decision. Its failures can still represent a real bug. Each decision stores the reason, local actor, timestamp, counts, inconsistency score, available repository IDs and references to run, report and result IDs. Failed assertions and setup errors remain visible in the evidence. Restoration closes the active entry and adds a second audit event.

Start the API as in Stage 1. In PowerShell, select a real project and a candidate identity from its analysis.

```powershell
$projectId = Read-Host 'Project ID'
$identity = Read-Host 'Exact candidate identity'
$url = "http://127.0.0.1:8000/api/projects/$projectId/quarantine"
$body = @{identity=$identity; reason=(Read-Host 'Reason for quarantine'); confirm=$true} | ConvertTo-Json
$entry = Invoke-RestMethod $url -Method Post -ContentType application/json -Body $body
Invoke-RestMethod $url
Invoke-RestMethod "$url/$($entry.id)"
Invoke-RestMethod "$url/$($entry.id)/recovery?window=10" | ConvertTo-Json -Depth 10
# Run only when you have decided to restore the test.
$restore = @{reason=(Read-Host 'Reason for restoration'); confirm=$true} | ConvertTo-Json
Invoke-RestMethod "$url/$($entry.id)/restore" -Method Post -ContentType application/json -Body $restore
Invoke-RestMethod "${url}?include_restored=true"
```

Addition requires mixed outcomes and the detector's minimum history (default 10, configurable via `min_runs`). Recovery uses SQLite run insertion order. By default, **the latest 10 distinct observations received after quarantine must all pass**. The `window` query parameter accepts 2–100. Fewer new observations yield insufficient evidence. A failure, error, skip, or incomplete run for that identity in a full window yields continued monitoring. Runs without the test and duplicate report uploads contribute zero observations. The response includes the recent window, earlier eligible counts, current metrics, and failure details. A recommendation invites human review. Imported reports may represent older executions, different revisions or different environments, so their arrival order alone cannot establish a fix.

The Stage 1 migration command archives verified legacy quarantine snapshots. To continue one explicitly, list `GET /api/projects/{project_id}/quarantine/legacy` and include its `legacy_id` with the matching identity, reason and confirmation in the add request. Adoption preserves the original decision inside the new event and starts a fresh monitoring window. The same snapshot can be adopted once. The existing `flakeguard.py quarantine` commands still manage their JSON registry independently.

## Stage 5 — Detection API

Each endpoint below is a read-only GET under `/api/projects/{project_id}`. The optional integer `min_runs` defaults to 10 and accepts values ≥ 1. It affects classification. The five-run comparison windows have their own evidence minimum.

| Endpoint | Response |
| --- | --- |
| `/analysis` | Existing map from identity to summary. Preserves `total`, `passes`, `failures`, `skips`, `scored_runs`, `score`, `classification` and the original `evidence` array. Adds `indicators`. |
| `/tests/detail?identity=…` | Exact project-scoped identity and the same summary fields. URL-encode the identity as a query value, including any path or parameter characters. Returns 404 for an identity without eligible history. |
| `/analytics` | Object containing `project_id`, `min_runs`, summed identity-execution counts `scored_runs` and `skips`, and the per-identity `tests` summary map. An empty project has zero counts and an empty map. |

A missing project returns 404. Invalid thresholds return 422. The dashboard, test detail and analytics pages use the shared project analysis already loaded by the workspace.

| Field within `indicators` | Shape and units |
| --- | --- |
| `failure_rate`, `wilson95` | Fraction from 0 to 1 and two-sided 95% Wilson bounds `{lower, upper}` in the same units. Both are null when `scored_runs` is zero. The existing summary `score` is already a percentage. |
| `timeline` | Array of per-run outcomes with `run_id`, numeric `database_id`, `status`, nullable UTC `timestamp`, `time_basis` (receipt or execution), nullable `duration_seconds` and nullable recorded `environment`, `repository`, `revision`. Ordered by UTC instant and database ID, with undated rows last. |
| `sequence` | `pairs`, `transitions`, `current_failure_streak`, `longest_failure_streak` over the scored sequence. Null when chronological evidence is unavailable. |
| `comparison` | Either `{reason: "..."}` or an object with `reason: null`, `recent` and `historical` samples (each has `n`, `failures`, `failure_rate`), `difference_pp` in percentage points and a descriptive `trend`. Also includes `recent_duration`, `historical_duration` and nullable `median_change_seconds`. |
| `duration` | `n`, `median_seconds`, `min_seconds`, `max_seconds`. Missing estimates are null. Comparison windows use this same shape. |
| `environment_comparisons` | Array of matched repository/revision/time groups. Each has `repository`, `revision`, `time_basis`, UTC `start` and `end`, and `groups` with environment label and failure-proportion sample. An empty list means the evidence does not support comparison. |

```powershell
$encoded = [uri]::EscapeDataString($identity)
Invoke-RestMethod "$projectApi/tests/detail?identity=$encoded&min_runs=10" | ConvertTo-Json -Depth 10
Invoke-RestMethod "$projectApi/analytics" | ConvertTo-Json -Depth 10
```

For formulas, inclusion rules, worked examples and interpretation, see [Detection methods](docs/DETECTION_METHODS.md).

## AI failure investigations

Open a test identity in **Flaky Tests** or the project's **Test Cases** view and choose **Investigate with AI**. Each report keeps the observed pattern, numbered evidence and developer-review hypotheses together. Select a dated entry under **Saved investigations** to review the evidence available at the time.

| Backend environment variable | Purpose |
| --- | --- |
| `FLAKEGUARD_AI_PROVIDER` | Select `openai` (default) or `gemini`. |
| `FLAKEGUARD_GEMINI_API_KEY` | Backend API key for the Gemini Developer API. |
| `FLAKEGUARD_GEMINI_MODEL` | Optional Gemini model ID, default `gemini-3.6-flash`. |
| `FLAKEGUARD_OPENAI_API_KEY` | Enables OpenAI investigations. Supply an OpenAI API key in the backend process environment or the repository's ignored `.env`. Leaving it unset keeps AI disabled and saved reports readable. |
| `FLAKEGUARD_OPENAI_MODEL` | Optional OpenAI Chat Completions model supporting JSON mode. Defaults to `gpt-4.1-mini`. |

Restart the backend with `python -m backend.serve` after changing its settings. Each developer-initiated analysis sends at most one request to the selected provider. Provider usage charges may apply. The request includes a shortened identity and name, classification and outcome statistics, up to 16 timeline rows, anonymous environment labels where recorded, and up to 12 bounded failure excerpts. Excerpts can contain application-specific information even after common credential patterns, URLs and personal paths are filtered. Review the original diagnostics before choosing to send them. The OpenAI request sets `store` to `false`. [OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data)

FlakeGuard requests AI analysis when a sampled failure has usable diagnostics or when the recorded failures support a comparison across environments or repeated outcomes (at least two passes and two failures). For sparser evidence it saves a local low-confidence report explaining the gap. Provider failures are retryable from the dashboard. Successful reports are immutable snapshots in the additive SQLite `investigations` table. Review any proposed fix before editing code or making a quarantine decision.

All three endpoints use the existing single-user loopback access policy. Project IDs scope requests within that local workspace. For list and detail reads, URL-encode the exact test identity.

| Method and path under `/api/projects/{project_id}` | Purpose |
| --- | --- |
| `POST /investigations` | Create and save a report. Example body `{"identity":"Example::check","min_runs":10}`. |
| `GET /investigations?identity=…` | Read provider availability and saved report headers, newest first. Use `limit` (1–100) and the last ID as `before` to page backwards. |
| `GET /investigations/{id}?identity=…` | Read a snapshot belonging to this project and test. |
