"""Project-scoped review decisions. Result and receipt rows are read-only here."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, StrictBool, StringConstraints
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError

from flakiness_detector import analyze_history
from run_repeated_tests import utc_timestamp
from .database import DB
from .models import GitHubSource, LegacyQuarantine, Project, QuarantineEntry, QuarantineEvent
from .reports import detector_history, project_runs

router = APIRouter(prefix="/api/projects/{project_id}/quarantine", tags=["Quarantine"])
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
NOTICE = "Quarantine records a review decision. Original failures remain evidence and may indicate a real bug."


class Decision(BaseModel):
    reason: Text
    confirm: StrictBool


class AddDecision(Decision):
    identity: Text
    min_runs: int = Field(default=10, ge=2)
    legacy_id: int | None = Field(default=None, gt=0)


def confirm(body):
    if not body.confirm:
        raise HTTPException(422, "Explicit confirmation is required.")


def project_exists(db, project_id):
    if db.get(Project, project_id) is None:
        raise HTTPException(404, "Project not found.")


def scoped_entry(db, project_id, entry_id):
    entry = db.get(QuarantineEntry, entry_id)
    if entry is None or entry.project_id != project_id:
        raise HTTPException(404, "Quarantine entry not found.")
    return entry


def observations(db, project_id, identity):
    runs = db.scalars(project_runs(project_id))
    rows = []
    for run in runs:
        cases = [c for c in run.results if c.identity == identity]
        if not cases:
            continue
        normalized = detector_history([run])[0]
        normalized["run_id"] = run.id
        summary = analyze_history([normalized], 1, include_unknown_exit=True).get(identity)
        rows.append({"run_id": run.id, "report_id": run.report_id, "legacy_run_id": run.legacy_id,
                     "timestamp": run.timestamp, "status": summary["evidence"][0]["status"] if summary else None,
                     "results": [{"id": c.id, "status": c.status, "failure": c.failure_message,
                                  "error": c.error_message, "failure_detail": c.failure_detail,
                                  "error_detail": c.error_detail} for c in cases]})
    return rows


def metrics(rows, identity, minimum=10):
    history = [{"run_id": r["run_id"], "pytest_exit_code": None,
                "tests": [{"identity": identity, "status": r["status"]}]} for r in rows if r["status"]]
    return analyze_history(history, minimum, include_unknown_exit=True).get(identity, {
        "total": 0, "passes": 0, "failures": 0, "skips": 0, "scored_runs": 0,
        "classification": "INSUFFICIENT HISTORY", "score": None, "evidence": []})


def snapshot(db, rows, identity, minimum):
    reports = [row["report_id"] for row in rows if row["report_id"]]
    repositories = db.scalars(select(GitHubSource.repository_id).where(
        GitHubSource.report_id.in_(reports)).distinct()).all()
    return {"minimum_runs": minimum, "summary": metrics(rows, identity, minimum),
            "repository_ids": repositories, "observations": rows}


def view(db, entry):
    events = db.scalars(select(QuarantineEvent).where(QuarantineEvent.entry_id == entry.id).order_by(QuarantineEvent.id))
    return {"id": entry.id, "project_id": entry.project_id, "identity": entry.identity,
            "legacy_id": entry.legacy_id, "active": entry.restored_at is None, "notice": NOTICE,
            "events": [{"action": e.action, "actor": e.actor, "reason": e.reason, "timestamp": e.timestamp,
                        "evidence": e.evidence} for e in events]}


@router.get("")
def entries(project_id: int, db: DB, include_restored: bool = False):
    project_exists(db, project_id)
    query = select(QuarantineEntry).where(QuarantineEntry.project_id == project_id)
    if not include_restored:
        query = query.where(QuarantineEntry.restored_at.is_(None))
    return [view(db, e) for e in db.scalars(query.order_by(QuarantineEntry.id))]


@router.get("/legacy")
def legacy_snapshots(project_id: int, db: DB):
    project_exists(db, project_id)
    rows = db.scalars(select(LegacyQuarantine).where(LegacyQuarantine.project_id == project_id))
    return [{"legacy_id": r.id, "archive": r.entry} for r in rows]


@router.post("", status_code=201)
def add(project_id: int, body: AddDecision, db: DB):
    confirm(body)
    db.execute(text("BEGIN IMMEDIATE"))
    project_exists(db, project_id)
    rows = observations(db, project_id, body.identity)
    baseline = max((r["run_id"] for r in rows), default=0)
    minimum = body.min_runs
    legacy = None
    if body.legacy_id is not None:
        legacy = db.get(LegacyQuarantine, body.legacy_id)
        if not legacy or legacy.project_id != project_id or legacy.identity != body.identity:
            raise HTTPException(404, "Matching legacy snapshot not found.")
        supporting = {r["run_id"] for r in legacy.entry["evidence"]["evidence"]}
        rows = [r for r in rows if r["legacy_run_id"] in supporting]
        minimum = legacy.entry["minimum_runs"]
    evidence = snapshot(db, rows, body.identity, minimum)
    if evidence["summary"]["classification"] != "FLAKY CANDIDATE":
        raise HTTPException(409, "Candidate evidence is insufficient for this decision.")
    if legacy:
        evidence["legacy_decision"] = legacy.entry
    entry = QuarantineEntry(project_id=project_id, identity=body.identity,
                            legacy_id=body.legacy_id, baseline_run_id=baseline)
    try:
        db.add(entry)
        db.flush()
        db.add(QuarantineEvent(entry_id=entry.id, action="quarantined", actor="local user",
                               reason=body.reason, evidence=evidence))
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "Test already active or legacy decision already adopted.") from error
    return view(db, entry)


@router.get("/{entry_id}")
def detail(project_id: int, entry_id: int, db: DB):
    entry = scoped_entry(db, project_id, entry_id)
    return {**view(db, entry), "current_observations": observations(db, project_id, entry.identity)}


@router.get("/{entry_id}/recovery")
def recovery(project_id: int, entry_id: int, db: DB, window: Annotated[int, Query(ge=2, le=100)] = 10):
    entry = scoped_entry(db, project_id, entry_id)
    rows = observations(db, project_id, entry.identity)
    new = [r for r in rows if r["run_id"] > entry.baseline_run_id]
    recent = new[-window:]
    if entry.restored_at:
        recommendation = "ALREADY RESTORED"
    elif len(recent) < window:
        recommendation = "INSUFFICIENT EVIDENCE"
    elif all(r["status"] == "PASS" for r in recent):
        recommendation = "REVIEW FOR RESTORATION"
    else:
        recommendation = "CONTINUE MONITORING"
    recent_ids = {r["run_id"] for r in recent}
    return {"recommendation": recommendation, "notice": NOTICE, "required_consecutive_passes": window,
            "rule": "Every run in the latest full post-decision window must pass. A skip or incomplete run breaks the streak.",
            "current": metrics(rows, entry.identity), "recent": recent,
            "historical": metrics([r for r in rows if r["run_id"] not in recent_ids], entry.identity),
            "observations": rows}


@router.post("/{entry_id}/restore")
def restore(project_id: int, entry_id: int, body: Decision, db: DB):
    confirm(body)
    entry = scoped_entry(db, project_id, entry_id)
    changed = db.execute(update(QuarantineEntry).where(QuarantineEntry.id == entry.id,
                         QuarantineEntry.restored_at.is_(None)).values(restored_at=utc_timestamp()))
    if not changed.rowcount:
        raise HTTPException(409, "Entry already restored.")
    rows = observations(db, project_id, entry.identity)
    decision = db.scalars(select(QuarantineEvent).where(QuarantineEvent.entry_id == entry.id)
                          .order_by(QuarantineEvent.id)).first()
    minimum = decision.evidence["minimum_runs"]
    db.add(QuarantineEvent(entry_id=entry.id, action="restored", actor="local user", reason=body.reason,
                           evidence=snapshot(db, rows, entry.identity, minimum)))
    db.commit()
    return view(db, entry)
