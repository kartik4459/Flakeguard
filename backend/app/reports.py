import hashlib
import xml.etree.ElementTree as ET
from collections import defaultdict
from io import BytesIO
from pathlib import PureWindowsPath

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from flakiness_detector import grouped_outcomes, summarize_outcomes
from junit_parser import parse_junit_report
from run_repeated_tests import test_identity
from .models import Receipt, Result, Run
from .schemas import ImportOutcome
from .indicators import indicators, observation, utc_time

MAX_BYTES = 10 * 1024 * 1024


def parse_results(content):
    cases = parse_junit_report(BytesIO(content), strict=True)
    if not cases:
        raise ValueError("Report contains no test cases.")
    return [Result(
        identity=test_identity(case) if case["named"] else None,
        name=case["name"], classname=case["classname"], file=case["file"],
        status=case["outcome"], duration=case["duration"], failure_message=case["failure_message"],
        error_message=case["error_message"], failure_detail=case["failure_detail"],
        error_detail=case["error_detail"],
    ) for case in cases]


def import_report(db, project_id, filename, content, *, record_source=None):
    filename = PureWindowsPath(filename).name or "report.xml"
    if len(content) > MAX_BYTES:
        return ImportOutcome(filename=filename, status="invalid", message="Report exceeds 10 MiB.")
    digest = hashlib.sha256(content).hexdigest()
    existing = select(Receipt.id).where(Receipt.project_id == project_id, Receipt.sha256 == digest)
    existing_id = db.scalar(existing)
    if existing_id is not None:
        if record_source:
            record_source(existing_id)
            db.commit()
        return ImportOutcome(filename=filename, status="duplicate", report_id=existing_id)

    try:
        results = parse_results(content)
    except (ET.ParseError, ValueError, LookupError) as error:
        return ImportOutcome(filename=filename, status="invalid", message=str(error))

    receipt = Receipt(project_id=project_id, filename=filename, sha256=digest)
    try:
        db.add(receipt)
        db.flush()
        db.add(Run(project_id=project_id, report_id=receipt.id, results=results))
        if record_source:
            record_source(receipt.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        existing_id = db.scalar(existing)
        if existing_id is None:
            raise
        if record_source:
            record_source(existing_id)
            db.commit()
        return ImportOutcome(filename=filename, status="duplicate", report_id=existing_id)
    return ImportOutcome(filename=filename, status="imported", report_id=receipt.id)


def project_runs(project_id):
    return select(Run).where(Run.project_id == project_id).options(selectinload(Run.results)).order_by(Run.id)


def detector_history(runs):
    history = []
    outcomes = {"PASSED": "PASS", "FAILED": "FAIL", "ERROR": "FAIL", "SKIPPED": "SKIPPED"}
    for run in runs:
        metadata = run.legacy_metadata or {}
        context = {}
        for key in ("environment", "repository", "revision"):
            value = metadata.get(key)
            context[key] = value.strip() or None if isinstance(value, str) else None
        history.append({
            "run_id": run.legacy_id or f"report-{run.report_id}",
            "database_id": run.id, "timestamp": utc_time(run.timestamp),
            "time_basis": "execution" if run.legacy_id else "receipt",
            "context": context,
            "pytest_exit_code": run.exit_code,
            "tests": [{"identity": case.identity, "status": outcomes[case.status], "duration": case.duration}
                      for case in run.results if case.identity is not None],
        })
    return history


def project_analysis(db, project_id, min_runs, identity=None):
    query = project_runs(project_id)
    if identity is not None:
        query = query.where(Run.results.any(Result.identity == identity)).options(
            selectinload(Run.results).load_only(Result.identity, Result.status, Result.duration))
    history = detector_history(db.scalars(query))
    grouped = defaultdict(list)
    for name, run, status, cases in grouped_outcomes(history, include_unknown_exit=True):
        if identity is None or name == identity:
            grouped[name].append(observation(run, status, cases))
    summaries = summarize_outcomes(grouped, min_runs)
    for name, rows in grouped.items():
        summaries[name]["indicators"] = indicators(rows)
    return summaries
