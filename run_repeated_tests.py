import json
import math
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from junit_parser import parse_junit_report

HISTORY_PATH = Path("result_history.json")
REPORTS_DIR = Path("junit_reports")
OUTCOMES = {"PASSED": "PASS", "FAILED": "FAIL", "SKIPPED": "SKIPPED"}


def utc_timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json_list(path):
    try:
        contents = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    if not contents.strip():
        return []
    try:
        records = json.loads(contents)
    except ValueError as error:
        raise ValueError(f"Invalid JSON in {path}: {error}") from error
    if not isinstance(records, list):
        raise ValueError(f"Expected a JSON list in {path}.")
    return records


@contextmanager
def lock_json(path):
    """Allow just one writer per JSON file during a read/update/write."""
    lock = path.with_suffix(".json.lock")
    try:
        with lock.open("x"):
            pass
    except FileExistsError as error:
        raise ValueError(f"{path} is locked by a writer. Try again after it finishes.") from error
    try:
        yield
    finally:
        lock.unlink()


def write_json_list(path, records):
    # Replace the old file only after writing a complete new copy beside it.
    temporary = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent,
        prefix=".flakeguard-", suffix=".tmp", delete=False,
    )
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            json.dump(records, temporary, indent=2, allow_nan=False)
            temporary.write("\n")
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def load_history():
    records = read_json_list(HISTORY_PATH)
    return validate_history(records)


def validate_history(records):
    seen_run_ids = set()
    for run in records:
        try:
            run_id = run["run_id"]
            if not isinstance(run_id, str) or not run_id or run_id in seen_run_ids:
                raise ValueError("missing or duplicate run ID")
            for field in ("target", "report", "timestamp"):
                if not isinstance(run[field], str) or not run[field].strip():
                    raise ValueError(f"invalid {field}")
            if datetime.fromisoformat(run["timestamp"]).tzinfo is None:
                raise ValueError("timestamp must include a timezone")
            if type(run["execution"]) is not int or run["execution"] < 1:
                raise ValueError("invalid execution number")
            if type(run["pytest_exit_code"]) is not int:
                raise ValueError("invalid pytest exit code")
            if not isinstance(run["tests"], list) or not run["tests"]:
                raise ValueError("missing test results")
            for test in run["tests"]:
                for field in ("identity", "name"):
                    if not isinstance(test[field], str) or not test[field].strip():
                        raise ValueError(f"invalid test {field}")
                if test["status"] not in OUTCOMES.values():
                    raise ValueError("unknown test status")
                duration = test["duration"]
                if duration is not None and (type(duration) not in (int, float)
                                             or not math.isfinite(duration) or duration < 0):
                    raise ValueError("invalid test duration")
                for field in ("failure_message", "error_message"):
                    if test[field] is not None and not isinstance(test[field], str):
                        raise ValueError(f"invalid {field}")
            seen_run_ids.add(run_id)
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"Invalid record in {HISTORY_PATH}: {error}") from error
    return records


def test_identity(case):
    source = case["source"]
    if not case["file"]:
        return f"{source}::{case['name']}" if source else case["name"]
    file_name = Path(case["file"]).as_posix()
    # Pytest's classname starts with the dotted module path, then any class name.
    module = file_name.removesuffix(".py").replace("/", ".")
    class_name = source.removeprefix(module + ".") if source not in (module, file_name) else ""
    return "::".join(part for part in (file_name, class_name, case["name"]) if part)


def run_repeated_tests(target, runs):
    load_history()  # Catch invalid history before starting pytest.
    batch_dir = REPORTS_DIR / uuid4().hex
    batch_dir.mkdir(parents=True)
    print(f"Saving XML reports in {batch_dir}", flush=True)
    totals = Counter()
    saved = 0
    incomplete = 0

    for execution in range(1, runs + 1):
        report = batch_dir / f"run-{execution:03d}.xml"
        timestamp = utc_timestamp()
        print(f"\nExecution {execution}/{runs} of {target}", flush=True)
        completed = subprocess.run([
            sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
            "-o", "junit_family=xunit1", f"--junit-xml={report}", "--", target,
        ])

        try:
            cases = parse_junit_report(report)
            if not cases:
                raise ValueError("report contains no test cases")
        except (ET.ParseError, OSError, ValueError) as error:
            print(f"Could not collect {report} (pytest exit {completed.returncode}): {error}", file=sys.stderr)
            incomplete += 1
            continue

        tests = []
        for case in cases:
            tests.append({
                "identity": test_identity(case),
                "name": case["name"],
                "status": OUTCOMES[case["status"]],
                "duration": case["duration"],
                "failure_message": case["failure_message"],
                "error_message": case["error_message"],
            })
        run = {
            "run_id": uuid4().hex,
            "execution": execution,
            "target": target,
            "timestamp": timestamp,
            "pytest_exit_code": completed.returncode,
            "report": report.as_posix(),
            "tests": tests,
        }
        with lock_json(HISTORY_PATH):
            history = load_history()
            history.append(run)
            write_json_list(HISTORY_PATH, history)
        saved += 1
        totals.update(test["status"] for test in tests)
        print(f"Saved {len(tests)} test case(s), run ID {run['run_id']} (pytest exit {completed.returncode}).")
        if completed.returncode not in (0, 1):
            incomplete += 1
            print("Pytest did not complete normally. These cases remain visible in history.", file=sys.stderr)
            if completed.returncode == 2:
                break

    print(f"\nSaved {saved}/{runs} executions. Incomplete executions: {incomplete}.")
    print(f"Recorded cases: {totals['PASS']} PASS, {totals['FAIL']} FAIL, {totals['SKIPPED']} SKIPPED.")
    return 2 if incomplete else int(totals["FAIL"] > 0)
