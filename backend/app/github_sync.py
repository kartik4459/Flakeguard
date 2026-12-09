from collections import Counter
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.dialects.sqlite import insert

from .github_archive import xml_members
from .github_client import MAX_ARCHIVE, artifact_view, fetch
from .models import GitHubSource, SyncedArtifact
from .reports import import_report


def artifacts_page(client, path, token, repo_id, run_id, page, per_page):
    data, more = fetch(client, f"{path}/actions/runs/{run_id}/artifacts", token,
                       params={"page": page, "per_page": per_page})
    return {"items": [artifact_view(item, repo_id, run_id) for item in data["artifacts"]], "has_more": more}


def import_artifact(db, client, token, repo, path, run, artifact):
    key = {"project_id": repo.project_id, "repository_id": repo.id,
           "run_id": run["id"], "artifact_id": artifact["id"]}
    if db.get(SyncedArtifact, key):
        return {"status": "duplicate", "reports": [], "message": "Artifact already synchronized."}
    expiry = artifact["expires_at"]
    if expiry is not None:
        try:
            expiry = datetime.fromisoformat(expiry)
        except (ValueError, TypeError):
            raise ValueError("Invalid artifact expiry timestamp.") from None
        if expiry.utcoffset() is None:
            raise ValueError("Artifact expiry requires a timezone.")
    if artifact["expired"] or expiry and expiry <= datetime.now(timezone.utc):
        raise ValueError("Artifact expired.")
    if (artifact["size_in_bytes"] or 0) > MAX_ARCHIVE:
        raise ValueError("Compressed artifact exceeds the size limit.")
    content = fetch(client, f"{path}/actions/artifacts/{artifact['id']}/zip", token, archive=True)
    members = xml_members(content)
    if not members:
        raise ValueError("Artifact contains no XML files.")
    details = {"repository": repo.metadata_snapshot, "run": run, "artifact": artifact}
    reports = []
    for member, xml in members:
        def record_source(report_id):
            db.execute(insert(GitHubSource).values(
                report_id=report_id, repository_id=repo.id, run_id=run["id"],
                artifact_id=artifact["id"], member=member, details=details,
            ).on_conflict_do_nothing())
        outcome = import_report(db, repo.project_id, member, xml, record_source=record_source)
        reports.append(outcome.model_dump())
    statuses = {entry["status"] for entry in reports}
    if "invalid" in statuses:
        return {"status": "invalid", "reports": reports}
    db.execute(insert(SyncedArtifact).values(**key).on_conflict_do_nothing())
    db.commit()
    return {"status": "imported" if "imported" in statuses else "duplicate", "reports": reports}


def sync_run(db, client, token, repo, path, run):
    items = []
    page = 1
    stopped = None
    while page <= 5:
        listing = artifacts_page(client, path, token, repo.id, run["id"], page, 50)
        for artifact in listing["items"]:
            try:
                outcome = import_artifact(db, client, token, repo, path, run, artifact)
            except ValueError as error:
                outcome = {"status": "invalid", "message": str(error)}
            except HTTPException as error:
                outcome = {"status": "failed", "http_status": error.status_code, "message": error.detail}
                if error.status_code in (401, 403, 429):
                    stopped = error.detail
            items.append({"artifact_id": artifact["id"], "name": artifact["name"], **outcome})
            if stopped:
                break
        if stopped or not listing["has_more"]:
            break
        page += 1
    if page > 5:
        stopped = "Limit of 250 artifacts per run reached."
    counts = Counter(item["status"] for item in items)
    return {"run_id": run["id"], "artifacts": items, "stopped": stopped,
            "counts": {s: counts[s] for s in ("imported", "duplicate", "invalid", "failed")}}
