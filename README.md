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
