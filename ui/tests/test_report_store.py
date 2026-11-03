"""Persistent completed-report archive contracts."""

from ui.report_store import ReportStore


def test_reopen_preserves_revision_and_separate_metadata(tmp_path):
    """Duplicates cannot overwrite signed-off exports; trash and notes survive reopening."""
    path = tmp_path / "reports.sqlite3"
    report = {
        "key": "session:2",
        "case_id": "DEMO-1",
        "revision": "2",
        "time": "10:00",
        "text": "frozen report",
        "json": "{}",
    }
    store = ReportStore(path)
    store.save(report)
    store.save(dict(report, text="overwritten"))
    store.set_note(report["key"], "Follow-up note")
    store.set_deleted(report["key"], True)
    reopened = ReportStore(path)
    rows = reopened.all()
    assert len(rows) == 1
    assert rows[0]["text"] == "frozen report"
    assert rows[0]["note"] == "Follow-up note"
    assert rows[0]["deleted"] == "1"
    reopened.set_deleted(report["key"], False)
    assert ReportStore(path).all()[0]["deleted"] == "0"


def test_manager_search_trash_restore_preserves_active_session(tmp_path, monkeypatch):
    """Management actions leave the physician's current draft/session intact."""
    import ui.report_store as storage
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(storage, "DEFAULT_DATABASE", tmp_path / "ui.sqlite3")
    store = storage.ReportStore()
    store.save(
        {
            "key": "old:1",
            "case_id": "DEMO-OLD",
            "revision": "1",
            "time": "11:00",
            "created_at": "2026-11-03T11:00:00",
            "patient": "TEST PATIENT",
            "text": "frozen",
            "json": "{}",
        }
    )
    app = AppTest.from_file("../app.py", default_timeout=15).run()
    identity = app.session_state["listening"].report.session_id
    next(r for r in app.radio if r.label == "Không gian làm việc").set_value(
        "Báo cáo đã hoàn thành"
    ).run()
    assert not app.exception
    next(t for t in app.text_input if t.label == "Tìm báo cáo").set_value("DEMO-OLD").run()
    next(b for b in app.button if b.label == "Chuyển vào thùng rác").click().run()
    assert not app.exception
    assert store.all()[0]["deleted"] == "1"
    next(s for s in app.selectbox if s.label == "Danh sách").set_value("Thùng rác").run()
    next(b for b in app.button if b.label == "Khôi phục báo cáo").click().run()
    assert not app.exception
    assert store.all()[0]["deleted"] == "0"
    assert app.session_state["listening"].report.session_id == identity


def test_manager_filters_pid_and_inclusive_completion_day(tmp_path, monkeypatch):
    """PID and date range filters combine without mixing other patients or days."""
    from datetime import date

    import ui.report_store as storage
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(storage, "DEFAULT_DATABASE", tmp_path / "pid.sqlite3")
    store = storage.ReportStore()
    for key, pid, day in [("a", "PID001", "03"), ("b", "PID002", "03"), ("c", "PID001", "04")]:
        store.save(
            {
                "key": key,
                "pid": pid,
                "case_id": key,
                "revision": "1",
                "time": f"10:00 · {day}/11/2026",
                "created_at": f"2026-11-{day}T10:00:00",
                "text": "sample",
                "json": "{}",
            }
        )
    app = AppTest.from_file("../app.py", default_timeout=15).run()
    app.radio(key="feature_page").set_value("Báo cáo đã hoàn thành").run()
    app.selectbox(key="archive_pid_filter").set_value("PID001").run()
    next(s for s in app.selectbox if s.label == "Thời gian").set_value("Khoảng ngày").run()
    app.date_input[0].set_value((date(2026, 11, 3), date(2026, 11, 3))).run()
    assert not app.exception
    frame = app.dataframe[0].value
    assert list(frame["PID"]) == ["PID001"]
    assert list(frame["Mã ca"]) == ["a"]
