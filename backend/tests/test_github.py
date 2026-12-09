import hashlib
import logging
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app import github_archive, github_client
from backend.app.github_archive import xml_members
from backend.app.github_client import fetch
from backend.app.github_routes import transport
from backend.app.main import app
from backend.app.models import GitHubAccount
from backend.tests.test_platform import live_server

BASE = "/api/github"
REPO = {"id": 7, "owner": {"login": "fixture"}, "name": "suite", "full_name": "fixture/suite",
        "visibility": "public", "default_branch": "main", "html_url": "https://github.com/fixture/suite"}
RUN = {"id": 15, "workflow_id": 3, "name": "tests", "head_sha": "123", "head_branch": "main",
       "repository": {"id": 7}, "status": "completed", "conclusion": "failure"}
ART = {"id": 28, "name": "checks", "expired": False, "workflow_run": {"id": 15, "repository_id": 7}}
XML = b'<testsuite><testcase name="case"><failure message="failure evidence"/></testcase></testsuite>'
PATH = BASE + "/repositories/7/runs/15"


def archive(entries):
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as zipped:
        for name, content in entries:
            zipped.writestr(name, content)
    return buffer.getvalue()


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setenv("FLAKEGUARD_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FLAKEGUARD_FERNET_KEY", Fernet.generate_key().decode())
    requests = []
    endpoints = {
        "/user": {"login": "fixture-user"},
        "/user/repos": [REPO],
        "/search/repositories": {"items": [REPO]},
        "/repositories/7": REPO,
        "/repos/fixture/suite/actions/runs": {"workflow_runs": [RUN]},
        "/repos/fixture/suite/actions/runs/15": RUN,
        "/repos/fixture/suite/actions/runs/15/artifacts": {"artifacts": [ART]},
        "/repos/fixture/suite/actions/artifacts/28/zip": httpx.Response(
            302, headers={"location": "https://example.blob.core.windows.net/store"}),
        "/store": archive([("nested/results.xml", XML)]),
    }

    def handle(request):
        requests.append(request)
        reply = endpoints[request.url.path]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, bytes):
            return httpx.Response(200, content=reply)
        if isinstance(reply, httpx.Response):
            return reply
        return httpx.Response(200, json=reply)

    with httpx.Client(transport=httpx.MockTransport(handle)) as upstream:
        app.dependency_overrides[transport] = lambda: upstream
        try:
            with live_server() as api:
                yield api, endpoints, requests
        finally:
            app.dependency_overrides.pop(transport)


def connect(api, token=None):
    return api.post(BASE + "/connect", headers={"Authorization": f"Bearer {token}"} if token else {})


def link(api, token=None):
    assert connect(api, token).status_code == 200
    pid = api.post("/api/projects", json={"name": "fixture project"}).json()["id"]
    assert api.post(BASE + "/repositories/connect", json={"repository_id": 7, "project_id": pid}).status_code == 201
    return pid


def test_credential_lifecycle(service, tmp_path, monkeypatch, caplog):
    api, endpoints, requests = service
    token = "fixture-only-credential"
    caplog.set_level(logging.INFO)
    with monkeypatch.context() as local:
        local.delenv("FLAKEGUARD_FERNET_KEY")
        assert connect(api, token).status_code == 503
        assert not requests
    endpoints["/user"] = httpx.Response(401, text=token)
    rejected = connect(api, token)
    assert rejected.status_code == 401 and token not in rejected.text
    assert api.get(BASE + "/status").json()["connected"] is False
    endpoints["/user"] = {"login": "fixture-user"}
    assert token not in connect(api, token).text
    with Session(app.state.engine) as db:
        saved = db.get(GitHubAccount, 1)
        assert github_client.decrypt(saved.ciphertext) == token
        assert token.encode() not in saved.ciphertext
    assert token.encode() not in (tmp_path / "platform.sqlite3").read_bytes()
    endpoints["/search/repositories"] = httpx.Response(
        200,
        json={"items": [REPO]},
        headers={
            "Link": '<https://api.github.com/search/repositories?page=3>; rel="next"'
        },
    )
    page = api.get(BASE + "/repositories?page=2&per_page=1&q=suite").json()
    assert page["has_more"] and page["items"][0]["id"] == 7
    assert requests[-1].url.path == "/search/repositories"
    assert requests[-1].url.params["page"] == "2"
    assert requests[-1].url.params["q"] == "suite is:public"
    assert requests[-1].headers["Authorization"] == "Bearer " + token
    assert token not in api.get(BASE + "/status").text and token not in caplog.text
    assert api.delete(BASE + "/disconnect").status_code == 204
    with Session(app.state.engine) as db:
        assert db.get(GitHubAccount, 1) is None


def test_public_sync_and_history(service):
    api, endpoints, requests = service
    assert api.get(BASE + "/repositories?q=fixture").json()["items"][0]["name"] == "suite"
    pid = link(api)
    runs = api.get(BASE + "/repositories/7/runs").json()["items"]
    assert runs[0]["workflow_id"] == 3 and runs[0]["completed_at"] is None
    assert api.get(PATH + "/artifacts").json()["items"][0]["id"] == 28
    assert api.get(BASE + "/status").json()["repositories"][0]["last_sync_at"] is None
    assert api.post(PATH + "/sync").json()["counts"]["imported"] == 1
    assert api.get(BASE + "/status").json()["repositories"][0]["last_sync_at"]
    repeat = api.post(BASE + "/repositories/7/sync?limit=1").json()["runs"][0]
    assert repeat["counts"]["duplicate"] == 1
    assert sum(req.url.path == "/store" for req in requests) == 1
    assert all("authorization" not in req.headers for req in requests)
    source_url = f"{BASE}/projects/{pid}/sources"
    source, = api.get(source_url).json()
    assert source["run"]["head_sha"] == "123" and source["repository"]["id"] == 7
    assert source["artifact"]["id"] == 28 and source["sha256"] == hashlib.sha256(XML).hexdigest()
    assert source["member"] == "nested/results.xml"
    assert api.delete(BASE + "/repositories/7").status_code == 204
    assert api.get(PATH + "/artifacts").status_code == 404
    assert api.delete(BASE + "/disconnect").status_code == 204
    assert api.get(source_url).json() == [source]
    case, = api.get(f"/api/projects/{pid}/runs").json()[0]["results"]
    assert case["failure_message"] == "failure evidence"


def test_download_and_membership_errors(service):
    api, endpoints, requests = service
    pid = link(api, "test-only-token")
    endpoints["/repos/fixture/suite/actions/runs/15"] = {**RUN, "repository": {"id": 9}}
    assert api.post(PATH + "/sync").status_code == 409
    endpoints["/repos/fixture/suite/actions/runs/15"] = RUN
    listing = "/repos/fixture/suite/actions/runs/15/artifacts"
    endpoints[listing] = {"artifacts": [{**ART, "workflow_run": {"id": 999}}]}
    assert api.post(PATH + "/sync").status_code == 409
    endpoints[listing] = {"artifacts": [{**ART, "expired": True}]}
    assert "expired" in api.post(PATH + "/sync").json()["artifacts"][0]["message"]
    assert not any(req.url.path.endswith("/zip") for req in requests)
    endpoints[listing] = {"artifacts": [ART]}
    endpoints["/store"] = httpx.ReadTimeout("fixture timeout")
    failed = api.post(PATH + "/sync").json()["artifacts"][0]
    assert failed["http_status"] == 504 and failed["status"] == "failed"
    assert "Authorization" not in requests[-1].headers
    endpoints[listing] = {"artifacts": [{**ART, "expires_at": "2025-01-01"}]}
    assert api.post(PATH + "/sync").json()["counts"]["invalid"] == 1
    endpoints[listing] = {"artifacts": [ART]}
    for payload in (b"not a zip", archive([("log.txt", b"text")]), archive([("bad.xml", b"<")])):
        endpoints["/store"] = payload
        assert api.post(PATH + "/sync").json()["counts"]["invalid"] == 1
    assert api.get(f"/api/projects/{pid}/reports").json() == []


@pytest.mark.parametrize(("code", "headers", "expected"), [
    (403, {}, 403), (403, {"X-RateLimit-Remaining": "0"}, 429), (404, {}, 404),
    (429, {"Retry-After": "30"}, 429), (500, {}, 502)])
def test_upstream_errors(code, headers, expected):
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(code, headers=headers))) as client:
        with pytest.raises(HTTPException) as caught:
            fetch(client, "/user", None)
        assert caught.value.status_code == expected


def test_malformed_upstream_collection(service):
    api, endpoints, _ = service
    endpoints["/search/repositories"] = {"items": "invalid"}
    assert api.get(BASE + "/repositories").status_code == 502


def test_zip_bounds_and_safe_names(monkeypatch):
    with pytest.raises(ValueError, match="unsafe"):
        xml_members(archive([("../outside.xml", XML)]))
    with monkeypatch.context() as local:
        local.setattr(github_archive, "MAX_ENTRIES", 1)
        with pytest.raises(ValueError, match="count"):
            xml_members(archive([("a", b""), ("b", b"")]))
    for limit in ("MAX_BYTES", "MAX_EXPANDED", "MAX_ARCHIVE"):
        with monkeypatch.context() as local:
            local.setattr(github_archive, limit, 4)
            with pytest.raises(ValueError, match="limit"):
                xml_members(archive([("a.xml", XML)]))
    monkeypatch.setattr(github_client, "MAX_ARCHIVE", 4)
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"12345"))) as client:
        with pytest.raises(HTTPException) as caught:
            fetch(client, "/artifact", None, archive=True)
        assert caught.value.status_code == 413
