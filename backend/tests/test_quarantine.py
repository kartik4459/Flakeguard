from backend.tests.test_platform import client, project, upload, xml


def test_lifecycle_isolation_and_audit(client):
    first = project(client, "first")
    second = project(client, "second")
    def root(pid):
        return f"/api/projects/{pid}/quarantine"
    def runs(pid):
        return client.get(f"/api/projects/{pid}/runs").json()
    body = {"identity": "Example::check", "reason": "Investigate intermittent timeout", "confirm": True, "min_runs": 2}
    for pid in (first, second):
        upload(client, pid, ("a.xml", xml()), ("b.xml", xml('<failure message="timeout"/>')))
    before = runs(first)
    assert client.post(root(first), json={**body, "confirm": False}).status_code == 422
    assert client.post(root(first), json={**body, "reason": " "}).status_code == 422
    added = client.post(root(first), json=body)
    assert added.status_code == 201
    eid = added.json()["id"]
    url = f"{root(first)}/{eid}"
    assert client.get(root(second)).json() == []
    assert client.get(f"{root(second)}/{eid}").status_code == 404
    assert client.post(root(second), json=body).status_code == 201
    assert client.post(root(first), json=body).status_code == 409
    event = client.get(url).json()["events"][0]
    assert event["reason"] == body["reason"] and event["evidence"]["summary"]["score"] == 50
    failure = event["evidence"]["observations"][1]
    assert failure["report_id"] == before[1]["report_id"] and failure["results"][0]["failure"] == "timeout"
    assert client.post(url + "/restore", json={"reason": "reviewed", "confirm": False}).status_code == 422
    restored = client.post(url + "/restore", json={"reason": "reviewed", "confirm": True}).json()
    assert not restored["active"] and restored["events"][0] == event
    assert restored["events"][1]["action"] == "restored"
    assert restored["events"][1]["evidence"]["minimum_runs"] == body["min_runs"]
    assert client.get(root(first)).json() == []
    assert client.get(root(first) + "?include_restored=true").json() == [restored]
    assert runs(first) == before and client.get(root(second)).json()[0]["active"]


def test_recovery_uses_new_project_observations(client):
    pid = project(client, "recovery")
    root = f"/api/projects/{pid}/quarantine"
    upload(client, pid, ("one.xml", xml()), ("two.xml", xml("<error/>")))
    eid = client.post(root, json={"identity": "Example::check", "reason": "mixed outcomes",
                                  "confirm": True, "min_runs": 2}).json()["id"]
    url = f"{root}/{eid}/recovery?window=2"
    upload(client, pid, ("three.xml", xml(timestamp="3")))
    assert client.get(url).json()["recommendation"] == "INSUFFICIENT EVIDENCE"
    upload(client, pid, ("four.xml", xml(timestamp="4")))
    decision = client.get(url).json()
    assert decision["recommendation"] == "REVIEW FOR RESTORATION"
    assert decision["historical"]["failures"] == 1 and decision["current"]["passes"] == 3
    upload(client, pid, ("five.xml", xml("<failure/>", "5")))
    assert client.get(url).json()["recommendation"] == "CONTINUE MONITORING"
    upload(client, pid, ("six.xml", xml("<skipped/>", "6")), ("seven.xml", xml(timestamp="7")))
    assert client.get(url).json()["recommendation"] == "CONTINUE MONITORING"
    assert client.get(root).json()[0]["active"]
