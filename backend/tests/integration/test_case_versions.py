"""Two screens on one case: nobody signs what they have not read or overwrites it unseen."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from app.adapters.storage.sql import SqlStore
from app.adapters.storage.tables import reports
from app.core.errors import ReportChangedError
from app.schemas.reports import (
    NewEvent,
    OverrideWrite,
    ReportCreate,
    SegmentSource,
    SlmRecord,
    StoredReport,
)
from app.services.reports import ReportService, load_builtin_templates
from app.services.reports.slm_answers import transcript_digest
from tests.helpers import API, create_report, say, seen, sign

LINE = "thùy phải 1/3 dưới có nhân đặc giảm âm bờ đều kích thước 12 x 8 x 9 mm"


def _view(client, rid: str) -> dict:
    return client.get(f"{API}/reports/{rid}").json()


def test_a_case_that_moved_on_is_not_signed(client) -> None:
    rid = create_report(client)
    read = say(client, rid, LINE)
    say(client, rid, "vi vôi hóa")  # another tab, after this physician read the case

    res = client.post(f"{API}/reports/{rid}/finalization", headers=seen(read))

    assert res.status_code == 409
    assert res.json()["error"]["code"] == "REPORT_CHANGED"
    now = _view(client, rid)
    assert res.json()["error"]["details"] == {"version": now["version"]}
    assert now["status"] == "draft"
    assert not any(f["status"] == "confirmed" for f in now["fields"].values())


def test_signing_names_the_version_that_was_read(client) -> None:
    rid = create_report(client)
    say(client, rid, LINE)
    res = client.post(f"{API}/reports/{rid}/finalization")
    assert (res.status_code, res.json()["error"]["code"]) == (428, "REPORT_VERSION_REQUIRED")
    assert _view(client, rid)["status"] == "draft"
    assert sign(client, rid).json()["status"] == "finalized"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PATCH", "", {"doctor_name": "Bác sĩ khác"}),
        ("PUT", "/overrides/gland.echotexture", {"value": "homogeneous"}),
        ("DELETE", "/overrides/gland.echotexture", None),
        ("POST", "/confirmations", {"kind": "suggestions"}),
        ("PUT", "/section-edits/conclusion", {"text": "khác"}),
        ("DELETE", "/section-edits/conclusion", None),
    ],
)
def test_a_change_made_on_an_old_screen_is_refused(client, method, path, body) -> None:
    rid = create_report(client)
    old = _view(client, rid)
    current = say(client, rid, LINE)
    url = f"{API}/reports/{rid}{path}"
    res = client.request(method, url, json=body, headers=seen(old))
    assert (res.status_code, res.json()["error"]["code"]) == (409, "REPORT_CHANGED")
    assert _view(client, rid) == current
    assert client.request(method, url, json=body, headers=seen(current)).status_code == 200


def test_the_print_mark_belongs_to_the_version_on_the_sheet(client) -> None:
    rid = create_report(client)
    say(client, rid, LINE)
    printed = sign(client, rid).json()
    client.delete(f"{API}/reports/{rid}/finalization")
    sign(client, rid)
    res = client.post(f"{API}/reports/{rid}/prints", headers=seen(printed))
    assert res.json()["error"]["code"] == "REPORT_CHANGED"
    assert _view(client, rid)["printed_at"] is None


def test_an_edited_template_counts_as_a_change_of_its_drafts(client) -> None:
    built_in = next(t for t in client.get(f"{API}/templates").json() if t["id"] == "nodule")
    body = {k: built_in[k] for k in ("name", "kind", "technique", "blocks", "phrases")}
    own = client.post(f"{API}/templates", json=body).json()
    rid = create_report(client, own["id"])
    read = say(client, rid, LINE)
    client.put(f"{API}/templates/{own['id']}", json={**body, "technique": "Đầu dò khác"})
    res = client.post(f"{API}/reports/{rid}/finalization", headers=seen(read))
    assert res.json()["error"]["code"] == "REPORT_CHANGED"


def test_a_malformed_version_is_an_error_not_ignored(client) -> None:
    rid = create_report(client)
    url = f"{API}/reports/{rid}/finalization"
    assert client.post(url, headers={"If-Match": "*"}).status_code == 422


# -- the store ---------------------------------------------------------------------


def _service(store: SqlStore, rules) -> ReportService:
    return ReportService(store, rules, load_builtin_templates())


def _case(store: SqlStore, rules) -> StoredReport:
    rid = _service(store, rules).create(ReportCreate(patient_id="p-demo-01")).id
    report = store.get_report(rid)
    assert report is not None
    return report


def test_the_second_save_of_one_copy_is_refused(db: SqlStore, rules) -> None:
    mine = _case(db, rules)
    theirs = db.get_report(mine.id)
    theirs.state.doctor_name = "Họ"
    db.save_report(theirs)
    mine.state.doctor_name = "Tôi"
    with pytest.raises(ReportChangedError):
        db.save_report(mine, [NewEvent(kind="updated", summary="mine")])
    assert db.get_report(mine.id).state.doctor_name == "Họ"
    assert "mine" not in [e.summary for e in db.list_events(mine.id)]


def test_a_change_is_not_kept_without_its_audit_entry(db: SqlStore, rules) -> None:
    report = _case(db, rules)
    report.state.doctor_name = "Không lưu"
    # pydantic is skipped on purpose: the database is what refuses this entry
    broken = NewEvent.model_construct(kind=None, summary="x", payload=None)
    with pytest.raises(Exception, match=r"(?i)null"):
        db.save_report(report, [broken])
    stored = db.get_report(report.id)
    assert (stored.state.doctor_name, stored.version) == ("", report.version)


def test_a_case_saved_before_versions_existed_can_still_be_changed(db, rules) -> None:
    report = _case(db, rules)
    body = report.model_dump(mode="json")
    del body["version"]
    with db.engine.begin() as conn:
        conn.execute(reports.update().where(reports.c.id == report.id).values(body=body))
    view = _service(db, rules).add_segment(report.id, LINE, SegmentSource.TYPED)
    assert view.version == 1


def test_no_line_is_lost_when_several_processes_write_one_case(db, rules) -> None:
    """One service per writer, as separate processes would have."""
    rid = _case(db, rules).id
    writers, each = 4, 5
    ready = threading.Barrier(writers)

    def write(writer: int) -> int:
        service = _service(db, rules)
        ready.wait()
        kept = 0
        for i in range(each):
            try:
                service.add_segment(rid, f"dòng {writer}-{i}", SegmentSource.TYPED)
                kept += 1
            except ReportChangedError:  # said so: the caller knows the line was not stored
                pass
        return kept

    with ThreadPoolExecutor(writers) as pool:
        kept = sum(pool.map(write, range(writers)))
    report = db.get_report(rid)
    assert len(report.state.transcript) == kept
    assert len([e for e in db.list_events(rid) if e.kind == "segment_added"]) == kept
    assert kept >= each  # retries let the writers get through


def test_only_one_of_two_signatures_on_one_version_counts(db, rules) -> None:
    service = _service(db, rules)
    rid = _case(db, rules).id
    version = service.add_segment(rid, LINE, SegmentSource.TYPED).version
    ready = threading.Barrier(2)

    def attempt(name: str) -> str:
        ready.wait()
        try:
            if name == "sign":
                _service(db, rules).finalize(rid, version)
            else:
                body = OverrideWrite(value="heterogeneous")
                _service(db, rules).set_override(rid, "gland.echotexture", body, version)
        except ReportChangedError:
            return "refused"
        return "kept"

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(attempt, ["sign", "edit"]))
    assert sorted(results) == ["kept", "refused"]
    assert db.get_report(rid).version == version + 1


def test_an_llm_answer_is_added_to_a_change_made_meanwhile(db, rules, monkeypatch) -> None:
    service = _service(db, rules)
    rid = _case(db, rules).id
    service.add_segment(rid, LINE, SegmentSource.TYPED)
    record = SlmRecord(
        transcript_hash=transcript_digest(db.get_report(rid)),
        model="m",
        request_version="v",
        error_code="SLM_TIMEOUT",
        finished_at=datetime.now(UTC),
        duration_s=1.0,
    )
    real, other = db.save_report, _service(db, rules)
    calls = []

    def save(report, events=()):
        if not calls:
            calls.append(1)
            other.set_override(rid, "gland.echotexture", OverrideWrite(value="homogeneous"))
        real(report, events)

    monkeypatch.setattr(service._store, "save_report", save)
    service.store_slm_result(rid, record)
    state = db.get_report(rid).state
    assert state.slm == record and "gland.echotexture" in state.overrides
    assert [e.kind for e in db.list_events(rid)].count("slm_extracted") == 1
