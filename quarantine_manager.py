from pathlib import Path

from flakiness_detector import analyze_history
from run_repeated_tests import load_history, lock_json, read_json_list, utc_timestamp, write_json_list

QUARANTINE_PATH = Path("quarantine.json")


def load_quarantine():
    entries = read_json_list(QUARANTINE_PATH)
    return validate_quarantine(entries)


def validate_quarantine(entries):
    seen = set()
    for entry in entries:
        try:
            for field in ("test", "reason", "timestamp"):
                if not isinstance(entry[field], str) or not entry[field].strip():
                    raise ValueError(f"invalid {field}")
            if entry["test"] in seen:
                raise ValueError(f"duplicate entry for {entry['test']}")
            observations = entry["evidence"]["evidence"]
            if not isinstance(observations, list) or any(
                item["status"] not in ("PASS", "FAIL", "SKIPPED")
                or not isinstance(item["run_id"], str)
                for item in observations
            ):
                raise ValueError("invalid execution evidence")
            seen.add(entry["test"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Invalid record in {QUARANTINE_PATH}: {error}") from error
    return entries


def add_to_quarantine(test, reason, min_runs, confirmed):
    if not confirmed:
        raise ValueError("Add --confirm to explicitly record this quarantine.")
    if not reason.strip():
        raise ValueError("Give a reason for quarantining the test.")
    summary = analyze_history(load_history(), min_runs).get(test)
    if summary is None or summary["classification"] != "FLAKY CANDIDATE":
        raise ValueError(f"{test} is not a flaky candidate at the {min_runs}-execution threshold.")

    with lock_json(QUARANTINE_PATH):
        entries = load_quarantine()
        if any(entry["test"] == test for entry in entries):
            raise ValueError(f"{test} is already quarantined.")
        entries.append({
            "test": test,
            "reason": reason.strip(),
            "timestamp": utc_timestamp(),
            "minimum_runs": min_runs,
            "evidence": summary,
        })
        write_json_list(QUARANTINE_PATH, entries)


def remove_from_quarantine(test):
    with lock_json(QUARANTINE_PATH):
        entries = load_quarantine()
        remaining = [entry for entry in entries if entry["test"] != test]
        if len(remaining) == len(entries):
            raise ValueError(f"{test} is not in the quarantine registry.")
        write_json_list(QUARANTINE_PATH, remaining)
