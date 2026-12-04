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
