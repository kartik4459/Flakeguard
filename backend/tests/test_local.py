import logging

import pytest
from io import BytesIO
import junit_parser

from backend.app.config import DEFAULT_ORIGINS, frontend_origins, load_settings
from backend.app.database import ROOT, data_directory
from backend.app.local_access import loopback
from backend.tests.test_platform import client, project, upload, xml


def test_configuration_precedence_and_private_errors(tmp_path, monkeypatch):
    settings = tmp_path / ".env"
    monkeypatch.setenv("FLAKEGUARD_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("FLAKEGUARD_FRONTEND_ORIGINS", raising=False)
    settings.write_text("# test\nFLAKEGUARD_DATA_DIR=ignored\nFLAKEGUARD_FRONTEND_ORIGINS=\n")
    load_settings(settings)
    assert data_directory() == tmp_path
    assert frontend_origins() == DEFAULT_ORIGINS.split(",")
    settings.write_text("UNSUPPORTED=private-example")
    with pytest.raises(ValueError, match="line 1") as error:
        load_settings(settings)
    assert "private-example" not in str(error.value)


def test_data_directory_is_outside_served_files(monkeypatch):
    monkeypatch.setenv("FLAKEGUARD_DATA_DIR", str(ROOT / "frontend" / "public"))
    with pytest.raises(ValueError, match="outside the frontend"):
        data_directory()


@pytest.mark.parametrize("value", ["*", "https://example.org", "http://localhost:99999", "http://localhost/path"])
def test_origin_configuration_rejects_invalid_settings(monkeypatch, value):
    monkeypatch.setenv("FLAKEGUARD_FRONTEND_ORIGINS", value)
    with pytest.raises(ValueError):
        frontend_origins()


def test_local_transport_and_cors(client):
    assert loopback(("127.0.0.1", 3000)) and loopback(("::1", 3000))
    assert not loopback(("192.0.2.1", 3000)) and not loopback(None)
    headers = {"origin": "http://127.0.0.1:5173", "access-control-request-method": "POST",
               "access-control-request-headers": "authorization,content-type"}
    reply = client.options("/api/github/connect", headers=headers)
    assert reply.status_code == 200 and reply.headers["access-control-allow-origin"] == headers["origin"]
    assert client.get("/api/health", headers={"Origin": "https://example.org"}).status_code == 403
    assert client.get("/api/health", headers={"Host": "example.org"}).status_code == 403
    assert client.get("/api/health").headers["cache-control"] == "no-store"


def test_validation_responses_and_app_logs_omit_input(client, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    marker = "private-test-value"
    response = client.post("/api/projects", json={"name": [marker]})
    assert response.status_code == 422 and marker not in response.text
    app_logs = [r.getMessage() for r in caplog.records if r.name == "uvicorn.error"]
    assert any("event=request" in line for line in app_logs)
    assert all(marker not in line for line in app_logs)


def test_upload_budget_and_parser_limits(client, caplog):
    assert client.post("/api/projects", json={"name": "x" * 65536}).status_code == 413
    pid = project(client, "limits")
    assert "event=request_failed" not in caplog.text
    # The upload route has a larger byte budget than JSON requests.
    padded = xml() + b" " * 65536
    rows = upload(client, pid, ("valid.xml", padded), ("decl.xml", b"<!DOCTYPE testsuite>" + xml()))
    assert [r["status"] for r in rows] == ["imported", "invalid"]
    many = [("files", (f"{i}.xml", xml(), "application/xml")) for i in range(33)]
    assert client.post(f"/api/projects/{pid}/reports/import", files=many).status_code == 400
    assert len(client.get(f"/api/projects/{pid}/runs").json()) == 1


@pytest.mark.parametrize("limit", ["MAX_REPORT_ELEMENTS", "MAX_REPORT_DEPTH"])
def test_strict_xml_structural_budget(monkeypatch, limit):
    monkeypatch.setattr(junit_parser, limit, 1)
    with pytest.raises(ValueError, match="element or nesting"):
        junit_parser.parse_junit_report(BytesIO(xml()), strict=True)
