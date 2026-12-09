from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from flakiness_detector import DEFAULT_MIN_RUNS
from .database import DB, data_directory, open_database
from .github_routes import router as github_router
from .investigations import (Identity, InvestigationHistory, InvestigationRequest, InvestigationView,
                             configured, investigate)
from .local_access import LocalAccess
from .quarantine import router as quarantine_router
from .models import Investigation, Project, Receipt
from .reports import MAX_BYTES, import_report, project_analysis, project_runs
from .schemas import ImportOutcome, ProjectCreate, ProjectView, ReceiptView, RunView


@asynccontextmanager
async def lifespan(application):
    engine = open_database(data_directory())
    application.state.engine = engine
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(title="FlakeGuard local API", lifespan=lifespan, max_body_size=64 * 1024,
              form_limits={"max_files": 32, "max_fields": 8})
app.add_middleware(LocalAccess)
app.include_router(github_router)
app.include_router(quarantine_router)
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
MinimumRuns = Annotated[int, Query(ge=1)]


def require_project(project_id: int, db: DB):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project not found.")
    return project


CurrentProject = Annotated[Project, Depends(require_project)]


@app.exception_handler(RequestValidationError)
async def validation_error(request, error):
    # Framework validation can include the submitted input, even for a malformed credential request.
    return JSONResponse({"detail": [{"loc": e["loc"], "type": e["type"], "msg": e["msg"]}
                                    for e in error.errors()]}, status_code=422)


@app.get("/api/health")
def health(db: DB):
    try:
        db.execute(select(Project.id).limit(1))
    except SQLAlchemyError:
        raise HTTPException(503, "Local database unavailable.") from None
    return {"status": "ok"}


@app.get("/api/projects", response_model=list[ProjectView])
def projects(db: DB, limit: Limit = 50, offset: Offset = 0):
    return db.scalars(select(Project).order_by(Project.id).offset(offset).limit(limit)).all()


@app.post("/api/projects", response_model=ProjectView, status_code=201)
def create_project(body: ProjectCreate, db: DB):
    project = Project(name=body.name)
    db.add(project)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "Project name already exists.") from error
    return project


@app.get("/api/projects/{project_id}", response_model=ProjectView)
def get_project(project: CurrentProject):
    return project


@app.post("/api/projects/{project_id}/reports/import", response_model=list[ImportOutcome], max_body_size=32 * 1024 * 1024)
def upload_reports(project: CurrentProject, files: list[UploadFile], db: DB):
    return [import_report(db, project.id, file.filename or "report.xml", file.file.read(MAX_BYTES + 1))
            for file in files]


@app.get("/api/projects/{project_id}/reports", response_model=list[ReceiptView])
def reports(project: CurrentProject, db: DB, limit: Limit = 50, offset: Offset = 0):
    query = select(Receipt).where(Receipt.project_id == project.id).order_by(Receipt.id)
    return db.scalars(query.offset(offset).limit(limit)).all()


@app.get("/api/projects/{project_id}/runs", response_model=list[RunView])
def runs(project: CurrentProject, db: DB, limit: Limit = 50, offset: Offset = 0):
    return db.scalars(project_runs(project.id).offset(offset).limit(limit)).all()


@app.get("/api/projects/{project_id}/analysis")
def analysis(project: CurrentProject, db: DB, min_runs: MinimumRuns = DEFAULT_MIN_RUNS):
    return project_analysis(db, project.id, min_runs)


@app.get("/api/projects/{project_id}/tests/detail")
def test_detail(project: CurrentProject, db: DB, identity: str, min_runs: MinimumRuns = DEFAULT_MIN_RUNS):
    summary = project_analysis(db, project.id, min_runs, identity).get(identity)
    if summary is None:
        raise HTTPException(404, "No eligible history for this test identity.")
    return {"identity": identity, **summary}


@app.get("/api/projects/{project_id}/analytics")
def analytics(project: CurrentProject, db: DB, min_runs: MinimumRuns = DEFAULT_MIN_RUNS):
    tests = project_analysis(db, project.id, min_runs)
    return {"project_id": project.id, "min_runs": min_runs, "tests": tests,
            "scored_runs": sum(t["scored_runs"] for t in tests.values()),
            "skips": sum(t["skips"] for t in tests.values())}


@app.post("/api/projects/{project_id}/investigations", response_model=InvestigationView, status_code=201)
def create_investigation(project: CurrentProject, db: DB, body: InvestigationRequest):
    return investigate(db, project.id, body)


@app.get("/api/projects/{project_id}/investigations", response_model=InvestigationHistory)
def investigation_history(project: CurrentProject, db: DB, identity: Identity, limit: Limit = 20,
                          before: Annotated[int | None, Query(gt=0)] = None):
    query = select(Investigation.id, Investigation.created_at).where(
        Investigation.project_id == project.id, Investigation.identity == identity)
    if before is not None:
        query = query.where(Investigation.id < before)
    rows = db.execute(query.order_by(Investigation.id.desc()).limit(limit + 1)).all()
    return {"enabled": configured(), "items": rows[:limit], "has_more": len(rows) > limit}


@app.get("/api/projects/{project_id}/investigations/{investigation_id}", response_model=InvestigationView)
def saved_investigation(project: CurrentProject, db: DB, identity: Identity, investigation_id: int):
    row = db.scalar(select(Investigation).where(Investigation.id == investigation_id,
                    Investigation.project_id == project.id, Investigation.identity == identity))
    if row is None:
        raise HTTPException(404, "Investigation not found for this test.")
    return row
