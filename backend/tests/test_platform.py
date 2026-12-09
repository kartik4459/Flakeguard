import hashlib
import json
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
import uvicorn
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import cli
from backend.app.main import app
from backend.app.migration import migrate
from backend.app.models import LegacyQuarantine, Run
from flakiness_detector import analyze_history


@contextmanager
def live_server():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        config = uvicorn.Config(app, log_level="error", ws="none")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    pytest.fail("Local API did not start.")
                time.sleep(0.01)
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as active:
                yield active
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            assert not thread.is_alive()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FLAKEGUARD_DATA_DIR", str(tmp_path / "data"))
    with live_server() as active:
        yield active


def project(client, name):
    response = client.post("/api/projects", json={"name": name})
    assert response.status_code == 201
    return response.json()["id"]


def upload(client, project_id, *files):
    response = client.post(f"/api/projects/{project_id}/reports/import",
                           files=[("files", (name, data, "application/xml")) for name, data in files])
    assert response.status_code == 200
    return response.json()


def xml(outcome="", timestamp="1"):
    return f'<testsuite timestamp="{timestamp}"><testcase name="check" classname="Example">{outcome}</testcase></testsuite>'.encode()


def test_projects_validation_and_persistence(client, tmp_path):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/projects").json() == []
    first = project(client, " first ")
    second = project(client, "second")
    assert client.get(f"/api/projects/{first}").json()["name"] == "first"
    assert client.get("/api/projects?offset=1&limit=1").json()[0]["id"] == second
    assert client.post("/api/projects", json={"name": "first"}).status_code == 409
    assert client.post("/api/projects", json={"name": "  "}).status_code == 422
    assert client.get("/api/projects?limit=0").status_code == 422
    for suffix in ("", "/reports", "/runs", "/analysis"):
        assert client.get("/api/projects/999" + suffix).status_code == 404
    assert client.post(f"/api/projects/{first}/reports/import").status_code == 422
    assert (tmp_path / "data" / "platform.sqlite3").is_file()


def test_single_and_nested_suites_preserve_evidence(client):
    pid = project(client, "parser")
    data = b"""<testsuites xmlns="urn:example"><testsuite><testcase name="p" classname="mod.C" file="mod.py" time="0"/>
    <testcase name="f"><failure message="expected value">assertion trace</failure></testcase></testsuite>
    <testsuite><testcase name="e"><error>setup trace</error></testcase>
    <testcase name="s" status="notrun"/><testcase time="invalid"/></testsuite></testsuites>"""
    entry, = upload(client, pid, ("some/path/input.xml", data))
    assert entry["status"] == "imported"
    receipt, = client.get(f"/api/projects/{pid}/reports").json()
    assert receipt["filename"] == "input.xml"
    assert receipt["sha256"] == hashlib.sha256(data).hexdigest()
    run, = client.get(f"/api/projects/{pid}/runs").json()
    assert run["report_id"] == receipt["id"] and run["project_id"] == pid
    cases = run["results"]
    assert [r["status"] for r in cases] == ["PASSED", "FAILED", "ERROR", "SKIPPED", "PASSED"]
    assert (cases[0]["identity"], cases[0]["duration"]) == ("mod.py::C::p", 0)
    assert (cases[1]["failure_message"], cases[1]["failure_detail"]) == ("expected value", "assertion trace")
    assert cases[2]["error_message"] == "setup trace"
    assert cases[4]["identity"] is None and cases[4]["duration"] is None
    assert cases[4]["name"] == "(unnamed test)"


def test_batch_atomicity_and_hashes(client):
    pid = project(client, "batch")
    files = [("ok.xml", xml()), ("renamed.xml", xml()), ("broken.xml", xml() + b"<"),
             ("empty.xml", b""), ("unsupported.xml", b"<html/>"), ("no-cases.xml", b"<testsuite/>"),
             ("changed.xml", xml(timestamp="2"))]
    outcomes = upload(client, pid, *files)
    assert [o["status"] for o in outcomes] == ["imported", "duplicate", "invalid", "invalid", "invalid", "invalid", "imported"]
    assert outcomes[0]["report_id"] == outcomes[1]["report_id"]
    assert all(o["message"] for o in outcomes[2:6])
    assert len(client.get(f"/api/projects/{pid}/runs").json()) == 2
    receipts = client.get(f"/api/projects/{pid}/reports").json()
    assert [r["filename"] for r in receipts] == ["ok.xml", "changed.xml"]


def test_simultaneous_duplicate(client):
    pid = project(client, "race")
    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(upload, client, pid, ("one.xml", xml())) for _ in range(2)]
        assert sorted(call.result()[0]["status"] for call in calls) == ["duplicate", "imported"]
    assert len(client.get(f"/api/projects/{pid}/runs").json()) == 1


def test_status_attributes_and_unsupported_status(client):
    pid = project(client, "attributes")
    data = b'<testsuite><testcase name="e" status="run" result="error"/></testsuite>'
    bad = data.replace(b'="error"', b'="unknown"')
    results = upload(client, pid, ("status.xml", data), ("unsupported.xml", bad))
    assert [r["status"] for r in results] == ["imported", "invalid"]
    run, = client.get(f"/api/projects/{pid}/runs").json()
    assert run["results"][0]["status"] == "ERROR"


def test_analysis_scoped_threshold_and_scoring(client):
    a = project(client, "one")
    b = project(client, "two")
    upload(client, a, ("1.xml", xml()), ("2.xml", xml("<error/>")), ("3.xml", xml("<skipped/>")))
    upload(client, b, ("1.xml", xml()))
    def summary(pid, query=""):
        return client.get(f"/api/projects/{pid}/analysis{query}").json()["Example::check"]
    assert summary(a)["classification"] == "INSUFFICIENT HISTORY"
    mixed = summary(a, "?min_runs=3")
    assert (mixed["classification"], mixed["score"], mixed["passes"], mixed["failures"], mixed["skips"]) == (
        "FLAKY CANDIDATE", 50, 1, 1, 1)
    assert summary(b, "?min_runs=1")["classification"] == "CONSISTENTLY PASSING"
    assert client.get(f"/api/projects/{a}/analysis?min_runs=0").status_code == 422
    c = project(client, "failing")
    upload(client, c, ("only.xml", xml("<failure/>")))
    assert summary(c, "?min_runs=1")["classification"] == "CONSISTENTLY FAILING"


def test_import_cli_missing_file_continues(client, tmp_path, monkeypatch, capsys):
    pid = project(client, "cli")
    good = tmp_path / "present.xml"
    good.write_bytes(xml())
    monkeypatch.setattr(sys, "argv", ["backend.cli", "import", "--project-id", str(pid),
                                      str(tmp_path / "missing.xml"), str(good)])
    assert cli.main() == 1
    assert "missing.xml" in capsys.readouterr().err
    assert len(client.get(f"/api/projects/{pid}/runs").json()) == 1


def test_detection_views_share_project_evidence(client):
    pid = project(client, "statistics")
    path = f"/api/projects/{pid}"
    other = f"/api/projects/{project(client, 'separate')}"
    assert client.get(path + "/analytics").json() == {
        "project_id": pid, "min_runs": 10, "tests": {}, "scored_runs": 0, "skips": 0}
    case = '<testcase file="dir/file.py" name="check" time="2"'
    xmls = [case + '/>', case + '/>' + case + '><error/></testcase>', case + '><skipped/></testcase>']
    upload(client, pid, *((str(i) + ".xml", ("<testsuite>" + body + "</testsuite>").encode())
                          for i, body in enumerate(xmls)))
    identity = "dir/file.py::check"
    params = {"min_runs": 3}
    summary = client.get(path + "/analysis", params=params).json()[identity]
    assert summary["classification"] == "FLAKY CANDIDATE"
    assert (summary["total"], summary["scored_runs"], summary["skips"], summary["score"]) == (3, 2, 1, 50)
    assert summary["evidence"][1] == {"run_id": "report-2", "status": "FAIL"}
    m = summary["indicators"]
    assert m["failure_rate"] == .5 and m["duration"]["n"] == 1
    assert m["sequence"]["transitions"] == 1 and m["environment_comparisons"] == []
    assert all(r["time_basis"] == "receipt" and r["timestamp"].endswith("+00:00") for r in m["timeline"])
    assert client.get(path + "/tests/detail", params={**params, "identity": identity}).json() == {
        "identity": identity, **summary}
    assert client.get(path + "/analytics", params=params).json()["tests"][identity] == summary
    assert client.get(other + "/tests/detail", params={"identity": identity}).status_code == 404
    assert client.get(path + "/analytics?min_runs=0").status_code == 422
    assert [r["status"] for r in client.get(path + "/runs").json()[1]["results"]] == ["PASSED", "ERROR"]


def test_detection_from_recorded_legacy_environment(client, tmp_path):
    pid = project(client, "recorded environments")
    records = []
    for env, outcome in [("runner-a", "FAIL"), ("runner-b", "PASS")]:
        for day in range(1, 6):
            records.append({"run_id": f"{env}-{day}", "target": "suite", "report": "absent.xml",
                            "execution": day, "pytest_exit_code": 1, "timestamp": f"2025-01-0{day}T12:00:00+05:30",
                            "repository": "team/repo", "revision": "abc", "environment": env,
                            "tests": [{"name": "test", "identity": "test", "status": outcome,
                                       "duration": day, "failure_message": None, "error_message": None}]})
    records.append({**records[0], "run_id": "interrupted", "pytest_exit_code": 2})
    (tmp_path / "result_history.json").write_text(json.dumps(records), encoding="utf-8")
    with Session(app.state.engine) as db:
        assert migrate(db, pid, tmp_path, tmp_path / "data")["result_history.json"]["migrated"] == 11
    summary = client.get(f"/api/projects/{pid}/tests/detail", params={"identity": "test"}).json()
    assert summary["scored_runs"] == 10 and summary["indicators"]["duration"]["median_seconds"] == 3
    cohort, = summary["indicators"]["environment_comparisons"]
    assert cohort["time_basis"] == "execution" and cohort["start"] == "2025-01-01T06:30:00.000000+00:00"
    assert [(g["environment"], g["n"], g["failure_rate"]) for g in cohort["groups"]] == [
        ("runner-a", 5, 1), ("runner-b", 5, 0)]


def test_migration_backup_idempotency_and_conflicts(client, tmp_path):
    pid = project(client, "legacy")
    cases = []
    for index, status in enumerate(("PASS", "FAIL")):
        cases.append({"run_id": str(index), "execution": index + 1, "target": "fixture.py",
                      "timestamp": "2025-01-01T00:00:00+00:00", "report": f"{index}.xml", "pytest_exit_code": index,
                      "tests": [{"identity": "fixture.py::check", "name": "check", "status": status,
                                 "duration": None, "failure_message": None,
                                 "error_message": "setup" if index else None}]})
    snapshot = analyze_history(cases, 2)["fixture.py::check"]
    registry = [{"test": "fixture.py::check", "reason": "review", "minimum_runs": 2,
                 "timestamp": cases[0]["timestamp"], "evidence": snapshot}]
    source = tmp_path / "legacy"
    source.mkdir()
    history = source / "result_history.json"
    invalid_rows = [{"run_id": "incomplete"}, {**cases[0], "run_id": "overflow", "pytest_exit_code": 2**100}]
    history.write_text(json.dumps(cases + invalid_rows), encoding="utf-8")
    (source / "quarantine.json").write_text(json.dumps(registry), encoding="utf-8")
    originals = {p.name: p.read_bytes() for p in source.iterdir()}
    directory = tmp_path / "data"
    with Session(app.state.engine) as db:
        first = migrate(db, pid, source, directory)
        second = migrate(db, pid, source, directory)
        assert first["result_history.json"] == {"migrated": 2, "invalid": 2, "skipped": 0}
        assert second["result_history.json"] == {"migrated": 0, "invalid": 2, "skipped": 2}
        assert first["quarantine.json"]["migrated"] == second["quarantine.json"]["skipped"] == 1
        assert db.scalar(select(LegacyQuarantine)).entry == registry[0]
        assert first["backup"] != second["backup"]
        for name, data in originals.items():
            assert (directory / "backups" / first["backup"] / name).read_bytes() == data
            assert (source / name).read_bytes() == data
        cases[0]["target"] = "changed.py"
        history.write_text(json.dumps(cases), encoding="utf-8")
        assert migrate(db, pid, source, directory)["result_history.json"]["invalid"] == 1
        assert db.scalar(select(Run).where(Run.legacy_id == "0")).legacy_metadata["target"] == "fixture.py"
    analyzed = client.get(f"/api/projects/{pid}/analysis?min_runs=2").json()["fixture.py::check"]
    assert {key: analyzed[key] for key in snapshot} == snapshot
    assert client.get(f"/api/projects/{pid}/runs").json()[1]["results"][0]["status"] == "ERROR"
    url = f"/api/projects/{pid}/quarantine"
    archive, = client.get(url + "/legacy").json()
    body = {"legacy_id": archive["legacy_id"], "identity": registry[0]["test"],
            "confirm": True, "reason": "Continue monitoring locally"}
    adopted = client.post(url, json=body)
    assert adopted.status_code == 201
    assert adopted.json()["events"][0]["evidence"]["legacy_decision"] == registry[0]
    assert client.post(url, json=body).status_code == 409


@pytest.mark.parametrize("upload_first", [True, False])
def test_xml_and_json_from_same_execution_count_once(client, tmp_path, upload_first):
    pid = project(client, "linked")
    report = tmp_path / "junit_reports" / "batch" / "first.xml"
    report.parent.mkdir(parents=True)
    report.write_bytes(xml())
    if upload_first:
        upload(client, pid, (report.name, report.read_bytes()))
    entry = {"run_id": "abc", "execution": 1, "target": "example.py",
             "timestamp": "2025-01-01T00:00:00+00:00", "report": "junit_reports/batch/first.xml",
             "pytest_exit_code": 0, "tests": [{"name": "check", "identity": "Example::check",
                 "status": "PASS", "duration": None, "failure_message": None, "error_message": None}]}
    (tmp_path / "result_history.json").write_text(json.dumps([entry]), encoding="utf-8")
    with Session(app.state.engine) as db:
        assert migrate(db, pid, tmp_path, tmp_path / "data")["result_history.json"]["migrated"] == 1
    assert upload(client, pid, (report.name, report.read_bytes()))[0]["status"] == "duplicate"
    run, = client.get(f"/api/projects/{pid}/runs").json()
    assert run["report_id"] and run["legacy_id"] == "abc"


def test_restart_preserves_reports(tmp_path, monkeypatch):
    monkeypatch.setenv("FLAKEGUARD_DATA_DIR", str(tmp_path))
    with live_server() as first:
        pid = project(first, "restart")
        upload(first, pid, ("report.xml", xml()))
    with live_server() as restarted:
        assert restarted.get(f"/api/projects/{pid}").json()["name"] == "restart"
        run, = restarted.get(f"/api/projects/{pid}/runs").json()
        assert run["results"][0]["status"] == "PASSED"


def test_legacy_cli_run_in_isolated_directory(tmp_path):
    root = Path(__file__).resolve().parents[2]
    def command(*args):
        return subprocess.run([sys.executable, str(root / "flakeguard.py"), *args], cwd=tmp_path,
                              capture_output=True, text=True, check=True).stdout
    assert "3 PASS, 0 FAIL" in command("run", "--target", str(root / "test_calculator.py"), "--runs", "1")
    assert "test_calculate_total_zero" in command("history")
    assert command("analyze").count("INSUFFICIENT HISTORY") == 3
    assert "empty" in command("quarantine", "list")


def test_migration_cli_rolls_back_unreadable_snapshot(client, tmp_path, monkeypatch, capsys):
    pid = project(client, "rollback")
    source = tmp_path / "source"
    source.mkdir()
    record = {"run_id": "one", "execution": 1, "target": "demo.py",
              "timestamp": "2025-01-01T00:00:00+00:00", "report": "missing.xml", "pytest_exit_code": 0,
              "tests": [{"identity": "c", "name": "c", "status": "PASS", "duration": 0,
                         "failure_message": None, "error_message": None}]}
    (source / "result_history.json").write_text(json.dumps([record]), encoding="utf-8")
    registry = source / "quarantine.json"
    registry.write_bytes(b"[")
    monkeypatch.setattr(sys, "argv", ["backend.cli", "migrate", "--project-id", str(pid), "--source", str(source)])
    assert cli.main() == 1
    assert "Invalid JSON" in capsys.readouterr().err
    assert client.get(f"/api/projects/{pid}/runs").json() == []
    saved, = (tmp_path / "data" / "backups").iterdir()
    assert (saved / "quarantine.json").read_bytes() == registry.read_bytes()
    registry.write_bytes(b"[]")
    for outcome in ("migrated", "skipped"):
        assert cli.main() == 0
        summary = json.loads(capsys.readouterr().out)
        assert summary["result_history.json"][outcome] == 1
        assert summary["unlinked_runs"] == 1
