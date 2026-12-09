"""Explicit, additive import of a backed-up Phase 1–6 JSON snapshot."""
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from uuid import uuid4

from sqlalchemy import select

from flakiness_detector import analyze_history
from quarantine_manager import validate_quarantine
from run_repeated_tests import read_json_list, validate_history
from .models import LegacyQuarantine, Project, Receipt, Result, Run
from .reports import MAX_BYTES, detector_history, parse_results, project_runs

SOURCES = ("result_history.json", "quarantine.json")
LEGACY_STATUS = {"PASS": "PASSED", "FAIL": "FAILED", "SKIPPED": "SKIPPED"}


def backup_sources(source, directory):
    backup = directory / "backups" / uuid4().hex
    backup.mkdir(parents=True)
    hashes = {}
    for name in SOURCES:
        path = source / name
        if path.is_file():
            content = path.read_bytes()
            (backup / name).write_bytes(content)
            hashes[name] = hashlib.sha256(content).hexdigest()
    if not hashes:
        raise ValueError("No legacy JSON files found in the selected source directory.")
    (backup / "sha256.json").write_text(json.dumps(hashes, indent=2), encoding="utf-8")
    for name, digest in hashes.items():
        if hashlib.sha256((backup / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Backup verification failed for {name}.")
    return backup, hashes


def known_xml(source, reference):
    # The Phase 1–6 runner writes XML below this directory. Never follow an
    # arbitrary path from a history file into the rest of the filesystem.
    path = (source / reference).resolve()
    root = source.resolve() / "junit_reports"
    if path.is_relative_to(root) and path.suffix.lower() == ".xml" and path.is_file():
        with path.open("rb") as stream:
            content = stream.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise ValueError("Referenced XML exceeds 10 MiB.")
        return path.name, content
    return None


def import_run(db, project_id, record, snapshot, source):
    validate_history([record])
    fingerprint = hashlib.sha256(json.dumps(record, sort_keys=True, allow_nan=False).encode()).hexdigest()
    existing = db.scalar(select(Run).where(Run.project_id == project_id, Run.legacy_id == record["run_id"]))
    if existing:
        if existing.fingerprint != fingerprint:
            raise ValueError("Existing run ID has different source data.")
        return "skipped"

    results = []
    for case in record["tests"]:
        status = LEGACY_STATUS[case["status"]]
        if case["error_message"] is not None:
            if status != "FAILED":
                raise ValueError("Legacy status conflicts with an error message.")
            status = "ERROR"
        if case["failure_message"] is not None and status not in {"ERROR", "FAILED"}:
            raise ValueError("Legacy status conflicts with a failure message.")
        results.append(Result(identity=case["identity"], name=case["name"], status=status,
                              duration=case["duration"], failure_message=case["failure_message"],
                              error_message=case["error_message"]))
    run = Run(project_id=project_id)
    artifact = known_xml(source, record["report"])
    if artifact is not None:
        filename, content = artifact
        parsed = parse_results(content)
        fields = ("identity", "name", "status", "duration", "failure_message", "error_message")
        if len(parsed) != len(results) or any(
            getattr(xml_case, field) != getattr(json_case, field)
            for xml_case, json_case in zip(parsed, results) for field in fields
        ):
            raise ValueError("Referenced XML differs from the JSON evidence.")
        digest = hashlib.sha256(content).hexdigest()
        receipt = db.scalar(select(Receipt).where(Receipt.project_id == project_id, Receipt.sha256 == digest))
        if receipt is None:
            receipt = Receipt(project_id=project_id, filename=filename, sha256=digest)
            db.add(receipt)
            db.flush()
            run.report_id = receipt.id
            run.results = parsed
        else:
            run = db.scalars(select(Run).where(Run.report_id == receipt.id)).one()
            if run.legacy_id is not None:
                raise ValueError("Two legacy run IDs refer to identical XML. Review their provenance.")
    else:
        run.results = results
    run.legacy_id = record["run_id"]
    run.timestamp = record["timestamp"]
    run.exit_code = record["pytest_exit_code"]
    run.fingerprint = fingerprint
    run.snapshot = snapshot
    run.legacy_metadata = {key: value for key, value in record.items() if key != "tests"}
    db.add(run)
    return "migrated"


def import_quarantine(db, project_id, entry, snapshot):
    validate_quarantine([entry])
    threshold = entry.get("minimum_runs")
    if type(threshold) is not int or threshold < 1 or datetime.fromisoformat(entry["timestamp"]).tzinfo is None:
        raise ValueError("Invalid legacy quarantine timestamp or minimum_runs.")
    summary = entry["evidence"]
    observations = summary["evidence"]
    run_ids = [item["run_id"] for item in observations]
    runs = db.scalars(project_runs(project_id).where(Run.legacy_id.in_(run_ids)))
    verified = analyze_history(detector_history(runs), threshold).get(entry["test"])
    if verified is None or verified["classification"] != "FLAKY CANDIDATE":
        raise ValueError("Supporting runs do not establish this candidate.")
    for field in verified:
        if field == "evidence":
            expected = {item["run_id"]: item["status"] for item in verified[field]}
            observed = {item["run_id"]: item["status"] for item in observations}
            if expected != observed or len(observed) != len(observations):
                raise ValueError("Observation disagrees with supporting run.")
        elif summary.get(field) != verified[field]:
            raise ValueError(f"Unverified quarantine evidence field: {field}.")
    existing = db.scalar(select(LegacyQuarantine).where(
        LegacyQuarantine.project_id == project_id, LegacyQuarantine.identity == entry["test"],
        LegacyQuarantine.timestamp == entry["timestamp"]))
    if existing:
        if existing.entry != entry:
            raise ValueError("Existing quarantine snapshot has different source data.")
        return "skipped"
    db.add(LegacyQuarantine(project_id=project_id, identity=entry["test"], timestamp=entry["timestamp"],
                            entry=entry, snapshot=snapshot))
    return "migrated"


def migrate(db, project_id, source, directory):
    backup, hashes = backup_sources(source, directory)
    try:
        # SQLite's legacy driver may defer BEGIN until the first write. Open
        # the outer transaction before using a savepoint for each source row.
        connection = db.connection()
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        report = import_snapshot(db, project_id, source, backup, hashes)
        db.commit()
        return report
    except Exception:
        db.rollback()
        raise


def import_snapshot(db, project_id, source, backup, hashes):
    if db.get(Project, project_id) is None:
        raise ValueError("Project not found. Create it and explicitly select its ID.")
    report = {"backup": backup.name, "missing_sources": [name for name in SOURCES if name not in hashes],
              "unlinked_runs": 0, "issues": []}
    for name, key in zip(SOURCES, ("run_id", "test")):
        rows = read_json_list(backup / name)
        # Reject every occurrence of an ambiguous ID, regardless of input order.
        keys = [row.get(key) if isinstance(row, dict) else None for row in rows]
        frequencies = Counter(value for value in keys if isinstance(value, str))
        counts = {"migrated": 0, "skipped": 0, "invalid": 0}
        for position, (row, value) in enumerate(zip(rows, keys), start=1):
            try:
                if not isinstance(value, str) or frequencies[value] != 1:
                    raise ValueError(f"Missing or repeated {key}.")
                with db.begin_nested():
                    if key == "run_id":
                        outcome = import_run(db, project_id, row, backup.name, source)
                        run = db.scalars(select(Run).where(Run.project_id == project_id, Run.legacy_id == value)).one()
                        if run.report_id is None:
                            report["unlinked_runs"] += 1
                    else:
                        outcome = import_quarantine(db, project_id, row, backup.name)
            except (ValueError, TypeError, LookupError, ET.ParseError, OverflowError) as error:
                outcome = "invalid"
                report["issues"].append(f"{name} record {position}: {error}")
            counts[outcome] += 1
        report[name] = counts
    for name in SOURCES:
        path = source / name
        digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        if digest != hashes.get(name):
            raise ValueError("Legacy files changed during migration. Retry using a stable snapshot.")
    return report
