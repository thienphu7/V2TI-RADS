"""Workspace checklist and immutable completed report contracts."""

from ui.demo.state import Fact
from ui.listening import ListeningSession
from ui.workspace_tools import pending_checks, save_completed


def test_checklist_hides_recorded_fields_and_returns_when_cleared():
    """Only missing facts remain in the live checklist."""
    session = ListeningSession.create()
    session.receive(session.report.session_id, 1, "recording", [])
    report = session.report
    assert "right_lobe" in pending_checks(report, "Khảo sát tuyến giáp")
    report.fields["right_lobe"] = Fact("17 x 14 x 56 mm", "manual")
    assert "right_lobe" not in pending_checks(report, "Khảo sát tuyến giáp")
    report.fields["right_lobe"] = Fact(None)
    assert "right_lobe" in pending_checks(report, "Khảo sát tuyến giáp")


def test_completed_snapshot_preserves_revision_after_future_edits():
    """Completed exports stay immutable and repeat clicks do not duplicate them."""
    session = ListeningSession.create()
    session.receive(session.report.session_id, 1, "finished", ["N1", "N2"])
    report = session.report
    history = []
    save_completed(report, history)
    frozen = history[0].copy()
    save_completed(report, history)
    assert len(history) == 1
    report.edit("N1.size_mm", "25")
    assert history[0] == frozen
    save_completed(report, history)
    assert len(history) == 2
    assert history[1]["text"] != frozen["text"]
