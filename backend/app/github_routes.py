from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .database import DB
from .github_client import cipher, decrypt, fetch, github_client, repository_view, run_view
from .github_sync import artifacts_page, sync_run
from .models import GitHubAccount, GitHubRepository, GitHubSource, Project, Receipt, RepositorySyncTime, SyncedArtifact
from run_repeated_tests import utc_timestamp

router = APIRouter(prefix="/api/github", tags=["GitHub"])
Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def transport():
    with github_client() as client:
        yield client


Client = Annotated[object, Depends(transport)]


class Association(BaseModel):
    repository_id: int = Field(gt=0)
    project_id: int = Field(gt=0)


def credential(db):
    account = db.get(GitHubAccount, 1)
    return decrypt(account.ciphertext) if account and account.ciphertext else None


def lookup_repo(client, token, repo_id):
    raw, _ = fetch(client, f"/repositories/{repo_id}", token)
    if raw.get("id") != repo_id:
        raise HTTPException(409, "Repository ID mismatch.")
    return repository_view(raw)


def connected(db, client, repo_id):
    repo = db.get(GitHubRepository, repo_id)
    if repo is None:
        raise HTTPException(404, "Repository is not connected.")
    token = credential(db)
    info = lookup_repo(client, token, repo_id)
    if repo.metadata_snapshot != info:
        repo.metadata_snapshot = info
        db.commit()
    return repo, token, f"/repos/{info['owner']}/{info['name']}"


@router.get("/status")
def status(db: DB):
    account = db.get(GitHubAccount, 1)
    links = db.scalars(select(GitHubRepository).order_by(GitHubRepository.id))
    times = dict(db.execute(select(RepositorySyncTime.repository_id, RepositorySyncTime.finished_at)).all())
    return {"connected": account is not None, "authenticated": bool(account and account.ciphertext),
            "login": account.login if account else None,
            "repositories": [{"project_id": row.project_id, "last_sync_at": times.get(row.id),
                              **row.metadata_snapshot} for row in links]}


@router.post("/connect")
def connect(request: Request, db: DB, client: Client):
    header = request.headers.get("authorization")
    login = ciphertext = None
    if header is not None:
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token.isascii() or not token or any(c.isspace() for c in token):
            raise HTTPException(400, "Use a bearer credential in the Authorization header.")
        key = cipher()
        user, _ = fetch(client, "/user", token)
        login = user.get("login")
        if not isinstance(login, str) or not login:
            raise HTTPException(502, "Invalid authenticated-user response.")
        ciphertext = key.encrypt(token.encode())
    account = db.get(GitHubAccount, 1)
    if account and account.login != login:
        raise HTTPException(409, "Disconnect before changing accounts or access mode.")
    db.merge(GitHubAccount(id=1, login=login, ciphertext=ciphertext))
    db.commit()
    return status(db)


@router.get("/repositories")
def repositories(db: DB, client: Client, page: Page = 1, per_page: PageSize = 30,
                 q: Annotated[str, Query(max_length=200)] = ""):
    token = credential(db)
    params = {"page": page, "per_page": per_page}

    if token and not q.strip():
        rows, more = fetch(client, "/user/repos", token, params=params)
        filtered = rows
    else:
        params["q"] = (q.strip() or "stars:>=0") + " is:public"
        data, more = fetch(client, "/search/repositories", token, params=params)
        filtered = data["items"]

    return {"items": [repository_view(r) for r in filtered], "has_more": more}

@router.post("/repositories/connect", status_code=201)
def associate(body: Association, db: DB, client: Client):
    if not db.get(GitHubAccount, 1):
        raise HTTPException(409, "Connect in public or authenticated mode first.")
    if not db.get(Project, body.project_id):
        raise HTTPException(404, "Project not found.")
    info = lookup_repo(client, credential(db), body.repository_id)
    db.add(GitHubRepository(id=body.repository_id, project_id=body.project_id, metadata_snapshot=info))
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "Repository already linked or project unavailable.") from error
    return {"project_id": body.project_id, **info}


@router.delete("/repositories/{repository_id}", status_code=204)
def unlink(repository_id: int, db: DB):
    repo = db.get(GitHubRepository, repository_id)
    if not repo:
        raise HTTPException(404, "Repository is not connected.")
    db.delete(repo)
    db.execute(delete(SyncedArtifact).where(SyncedArtifact.repository_id == repository_id))
    db.commit()


@router.delete("/disconnect", status_code=204)
def disconnect(db: DB):
    for model in (SyncedArtifact, GitHubRepository, GitHubAccount):
        db.execute(delete(model))
    db.commit()


def runs_page(client, token, repo, path, page, per_page):
    data, more = fetch(client, path + "/actions/runs", token, params={"page": page, "per_page": per_page})
    return {"items": [run_view(r, repo.id) for r in data["workflow_runs"]], "has_more": more}


@router.get("/repositories/{repository_id}/runs")
def runs(repository_id: int, db: DB, client: Client, page: Page = 1, per_page: PageSize = 30):
    repo, token, path = connected(db, client, repository_id)
    return runs_page(client, token, repo, path, page, per_page)


def selected(client, token, repo, path, run_id):
    raw, _ = fetch(client, f"{path}/actions/runs/{run_id}", token)
    if raw.get("id") != run_id:
        raise HTTPException(409, "Workflow run ID mismatch.")
    return run_view(raw, repo.id)


@router.get("/repositories/{repository_id}/runs/{run_id}/artifacts")
def artifacts(repository_id: int, run_id: int, db: DB, client: Client, page: Page = 1, per_page: PageSize = 30):
    repo, token, path = connected(db, client, repository_id)
    selected(client, token, repo, path, run_id)
    return artifacts_page(client, path, token, repo.id, run_id, page, per_page)


@router.post("/repositories/{repository_id}/runs/{run_id}/sync")
def selected_sync(repository_id: int, run_id: int, db: DB, client: Client):
    repo, token, path = connected(db, client, repository_id)
    run = selected(client, token, repo, path, run_id)
    summary = sync_run(db, client, token, repo, path, run)
    db.merge(RepositorySyncTime(repository_id=repo.id, finished_at=utc_timestamp()))
    db.commit()
    return summary


@router.post("/repositories/{repository_id}/sync")
def latest(repository_id: int, db: DB, client: Client, limit: Annotated[int, Query(ge=1, le=10)] = 3):
    repo, token, path = connected(db, client, repository_id)
    listing = runs_page(client, token, repo, path, 1, limit)
    summaries = []
    for run in listing["items"]:
        summary = sync_run(db, client, token, repo, path, run)
        summaries.append(summary)
        if summary["stopped"]:
            break
    db.merge(RepositorySyncTime(repository_id=repo.id, finished_at=utc_timestamp()))
    db.commit()
    return {"runs": summaries}


@router.get("/projects/{project_id}/sources")
def sources(project_id: int, db: DB, page: Page = 1, per_page: PageSize = 30):
    if db.get(Project, project_id) is None:
        raise HTTPException(404, "Project not found.")
    rows = db.execute(select(GitHubSource, Receipt.sha256).join(Receipt).where(
        Receipt.project_id == project_id).order_by(GitHubSource.id).offset((page - 1) * per_page).limit(per_page))
    return [{"report_id": source.report_id, "sha256": digest, "member": source.member, **source.details}
            for source, digest in rows]
