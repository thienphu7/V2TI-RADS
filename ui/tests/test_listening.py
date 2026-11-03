"""Contracts for one-click synthetic listening sessions."""

from ui.listening import ListeningSession


def test_start_and_final_events_automatically_build_the_draft():
    """A recording click starts a case; finalized samples populate stable nodules."""
    session = ListeningSession.create()
    assert session.status == "idle"
    assert session.receive(session.report.session_id, 1, "recording", [])
    assert session.report.fields["N1.size_mm"].value is None
    assert session.receive(session.report.session_id, 2, "recording", ["N1"])
    assert session.report.fields["N1.size_mm"].value == "15"
    assert session.report.fields["N2.size_mm"].value is None
    assert session.receive(session.report.session_id, 3, "finished", ["N1", "N2"])
    assert session.report.fields["N2.size_mm"].value == "8"
    assert session.report.validation_revision == session.report.report_revision
    assert session.report.assessments()["N1"] is not None


def test_listening_rejects_foreign_out_of_order_and_duplicate_events():
    """Late browser events cannot affect another case or duplicate final text."""
    session = ListeningSession.create()
    assert not session.receive("old-session", 1, "recording", ["N1"])
    assert not session.report.fields
    assert not session.receive(session.report.session_id, 1, "recording", ["N2"])
    assert session.receive(session.report.session_id, 2, "recording", ["N1"])
    revision = session.report.report_revision
    transcript = session.report.transcript
    assert not session.receive(session.report.session_id, 2, "recording", ["N1"])
    assert not session.receive(session.report.session_id, 1, "recording", [])
    assert session.receive(session.report.session_id, 3, "paused", ["N1"])
    assert session.report.report_revision == revision
    assert session.report.transcript == transcript


def test_next_segment_preserves_manual_fields_with_explicit_proposal():
    """Automatic updates never overwrite a physician's pending nodule edits."""
    session = ListeningSession.create()
    session.receive(session.report.session_id, 1, "recording", ["N1"])
    session.report.edit("N2.size_mm", "12")
    session.receive(session.report.session_id, 2, "finished", ["N1", "N2"])
    assert session.report.fields["N2.size_mm"].value == "12"
    assert session.report.proposals
    assert session.report.assessments()["N2"] is None


def test_stepwise_scenarios_match_the_one_click_recording_flow():
    """Scenario controls change fixture behavior while retaining one workflow."""
    missing = ListeningSession.create("B")
    missing.receive(missing.report.session_id, 1, "recording", [])
    missing.receive(missing.report.session_id, 2, "recording", ["N1"])
    missing.receive(missing.report.session_id, 3, "finished", ["N1", "N2"])
    assert missing.completed == ["N1"]
    assert missing.report.fields["N2.margin"].value is None

    failed = ListeningSession.create("C")
    assert failed.receive(failed.report.session_id, 1, "recording", [])
    assert failed.status == "error" and failed.report.error
    assert failed.receive(failed.report.session_id, 2, "retry", [])
    assert failed.status == "recording" and not failed.report.error
    assert failed.receive(failed.report.session_id, 3, "recording", [])
    assert failed.status == "recording" and not failed.report.error
    assert failed.receive(failed.report.session_id, 4, "recording", ["N1"])
    assert failed.receive(failed.report.session_id, 5, "finished", ["N1", "N2"])
    assert failed.completed == ["N1", "N2"]

    delayed = ListeningSession.create("D")
    delayed.receive(delayed.report.session_id, 1, "recording", [])
    assert delayed.report.fields["N1.size_mm"].value == "20"
    assert delayed.receive(delayed.report.session_id, 2, "recording", ["N1"])
    assert delayed.completed == ["N1"]
    assert delayed.report.fields["N1.size_mm"].value == "20"
    assert "từ chối" in delayed.report.notice

    segmented = ListeningSession.create("E")
    assert segmented.receive(segmented.report.session_id, 1, "recording", [])
    assert segmented.receive(segmented.report.session_id, 2, "recording", ["N1"])
    assert segmented.completed == ["N1"]
    assert segmented.status == "recording"
    assert segmented.report.fields["N2.size_mm"].value is None
    assert segmented.receive(segmented.report.session_id, 3, "paused", ["N1"])
    assert segmented.status == "paused"
    assert segmented.receive(segmented.report.session_id, 4, "finished", ["N1", "N2"])
    assert segmented.completed == ["N1", "N2"]
