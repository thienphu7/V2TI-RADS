"""HTTP parity and revision guards for the React prototype bridge."""

import sqlite3

from fastapi.testclient import TestClient
from ui.report_store import ReportStore
from ui.web_api import create_app


def test_revision_guard_protected_edit_and_archive(tmp_path):
    """Reject stale writes and retain immutable archive content across reopening."""
    client = TestClient(create_app(tmp_path / "reports.sqlite3"))
    state = client.post("/api/demo/sessions", json={}).json()
    route = f"/api/demo/sessions/{state['session_id']}/actions"

    def act(kind, **kwargs):
        nonlocal state
        response = client.post(route, json={"kind": kind, "revision": state["revision"], **kwargs})
        assert response.status_code == 200, response.text
        state = response.json()

    act("event", status="recording", sequence=0, completed=[])
    old_revision = state["revision"]
    act("edit", path="N1.size_mm", value="20")
    rejected = client.post(
        route, json={"kind": "edit", "revision": old_revision, "path": "N1.size_mm", "value": "99"}
    )
    assert rejected.status_code == 409
    act("event", sequence=1, status="finished", completed=["N1", "N2"])
    assert state["fields"]["N1.size_mm"]["value"] == "20"
    assert state["proposals"]
    assert (
        client.post(route, json={"kind": "complete", "revision": state["revision"]}).status_code
        == 422
    )
    act("identity", value="TEST-001")
    queued_sequence = state["sequence"] + 1
    act("complete")
    stale_event = client.post(
        route,
        json={
            "kind": "event",
            "revision": state["revision"],
            "sequence": queued_sequence,
            "status": "recording",
            "completed": state["completed"],
        },
    )
    assert stale_event.status_code == 409
    archived = client.get("/api/demo/reports").json()
    assert len(archived) == 1 and archived[0]["pid"] == "TEST-001"
    assert "20" in archived[0]["text"]
    act("edit", path="N1.size_mm", value="25")
    assert client.get("/api/demo/reports").json()[0]["text"] == archived[0]["text"]
    key = archived[0]["key"]
    assert (
        client.patch(f"/api/demo/reports/{key}", json={"note": "test", "deleted": True}).status_code
        == 200
    )
    reopened = TestClient(create_app(tmp_path / "reports.sqlite3"))
    assert reopened.get("/api/demo/reports").json()[0]["deleted"] == "1"
    assert reopened.patch(f"/api/demo/reports/{key}", json={"deleted": False}).status_code == 200
    assert client.get("/api/demo/sessions/unknown").status_code == 404


def test_retry_benchmark_and_transcript_staleness(tmp_path):
    """Preserve synthetic error recovery and benchmark transcript invalidation."""
    client = TestClient(create_app(tmp_path / "reports.sqlite3"))
    config = client.get("/api/demo/config").json()
    assert len(config["benchmarks"]) == 180
    state = client.post("/api/demo/sessions", json={"scenario": "C"}).json()
    route = f"/api/demo/sessions/{state['session_id']}/actions"
    state = client.post(
        route,
        json={
            "kind": "event",
            "revision": 0,
            "sequence": 0,
            "status": "recording",
            "completed": [],
        },
    ).json()
    assert state["status"] == "error"
    state = client.post(route, json={"kind": "retry", "revision": state["revision"]}).json()
    assert state["status"] == "recording" and not state["error"]
    case = config["benchmarks"][0]["id"]
    state = client.post("/api/demo/sessions", json={"benchmark_id": case}).json()
    route = f"/api/demo/sessions/{state['session_id']}/actions"
    state = client.post(
        route,
        json={
            "kind": "event",
            "revision": 0,
            "sequence": 0,
            "status": "finished",
            "completed": [x["id"] for x in state["samples"]],
        },
    ).json()
    assert state["transcript"] and state["fields"]
    state = client.post(
        route,
        json={
            "kind": "transcript",
            "revision": state["revision"],
            "value": "Edited synthetic transcript",
        },
    ).json()
    assert state["extraction_stale"]


def test_failed_completion_does_not_mark_report_saved(tmp_path, monkeypatch):
    """A storage error keeps the current draft and exposes a retryable HTTP error."""
    client = TestClient(create_app(tmp_path / "reports.sqlite3"))
    state = client.post("/api/demo/sessions", json={}).json()
    route = f"/api/demo/sessions/{state['session_id']}/actions"
    state = client.post(route, json={"kind": "identity", "revision": 0, "value": "QA"}).json()
    state = client.post(
        route,
        json={
            "kind": "event",
            "revision": state["revision"],
            "sequence": 0,
            "status": "recording",
            "completed": ["N1"],
        },
    ).json()

    def fail_save(self, report):
        raise sqlite3.OperationalError("synthetic failure")

    monkeypatch.setattr(ReportStore, "save", fail_save)
    response = client.post(route, json={"kind": "complete", "revision": state["revision"]})
    assert response.status_code == 503
    recovered = client.get(f"/api/demo/sessions/{state['session_id']}").json()
    assert recovered["saved_revision"] is None
    assert recovered["fields"] == state["fields"]
    assert recovered["transcript"] == state["transcript"]
