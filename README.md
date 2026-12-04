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
