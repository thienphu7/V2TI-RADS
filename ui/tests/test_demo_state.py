"""Behavioral contracts for the isolated synthetic UI state."""

import json

from ui.demo.state import DemoState


def ready(scenario="A"):
    """Ready."""
    state = DemoState.create(scenario)
    state.receive_input("demo")
    assert state.complete(state.begin("asr"))
    assert state.complete(state.begin("extract"))
    return state


def test_edit_invalidates_checks_and_review_and_exports_current_fields():
    """Edit invalidates checks and review and exports current fields."""
    state = ready()
    state.validate()
    state.review()
    revision = state.report_revision
    state.edit("N1.size_mm", "19")
    assert state.report_revision == revision + 1
    assert state.reviewed_revision is None
    assert state.validation_revision == revision
    state.validate()
    assert state.assessments()["N1"] is None
    payload = json.loads(state.export_json())
    assert payload["fields"]["N1.size_mm"]["value"] == "19"
    assert payload["report_revision"] == state.report_revision
    assert "19" in state.export_text()
    assert state.fields["N2.size_mm"].value == "8"


def test_late_results_reject_revision_and_session_without_mutation():
    """Late results reject revision and session without mutation."""
    state = ready()
    operation = state.begin("extract")
    state.edit("N1.size_mm", "21")
    assert not state.complete(operation)
    assert state.fields["N1.size_mm"].value == "21"
    other = DemoState.create("A")
    assert not other.complete(operation)
    assert not other.fields


def test_transcript_change_blocks_fixture_extraction():
    """Transcript change blocks fixture extraction."""
    state = ready()
    state.edit_transcript("Nội dung sửa tổng hợp")
    assert state.extraction_stale
    assert state.begin("extract") is None
    assert all(value is None for value in state.assessments().values())


def test_failure_requires_explicit_retry_preserves_draft():
    """Failure requires explicit retry preserves draft."""
    state = ready()
    state.edit("conclusion", "Bản nháp đã sửa")
    state.fail_next = "extract"
    operation = state.begin("extract")
    assert not state.complete(operation)
    assert state.error
    assert state.fields["conclusion"].value == "Bản nháp đã sửa"
    assert state.complete(state.begin("extract"))
    assert state.fields["conclusion"].value == "Bản nháp đã sửa"


def test_missing_fields_stay_missing_and_manual_source_is_visible():
    """Missing fields stay missing and manual source is visible."""
    state = ready("B")
    assert state.fields["N2.margin"].value is None
    assert "N2.margin" in state.missing()
    state.edit("N2.margin", "Bờ do bác sĩ nhập")
    assert "N2.margin" not in state.missing()
    assert state.fields["N2.margin"].source == "physician"
    assert state.assessments()["N2"] is None


def test_replay_is_idempotent_and_proposes_instead_of_overwriting():
    """Replay is idempotent and proposes instead of overwriting."""
    state = ready("E")
    state.edit("N1.size_mm", "20")
    state.replay_next()
    assert state.partial_transcript
    state.replay_next()
    assert not state.partial_transcript
    assert state.fields["N1.size_mm"].value == "20"
    assert state.proposals
    revision = state.report_revision
    state.replay_duplicate()
    assert state.report_revision == revision
    assert len(state.segments) == 1
    proposal = next(iter(state.proposals))
    state.resolve_proposal(proposal, accept=True)
    assert state.fields["N1.size_mm"].value == "16"
    assert state.fields["N1.size_mm"].source == "physician"
    state.paused = True
    cursor = state.replay_cursor
    state.replay_next()
    assert state.replay_cursor == cursor


def test_new_case_has_no_previous_case_state():
    """New case has no previous case state."""
    old = ready()
    old.validate()
    old.review()
    new = DemoState.create("B")
    assert new.session_id != old.session_id
    assert new.case_id != old.case_id
    assert new.report_revision == 0
    assert not new.fields and not new.transcript and not new.proposals
    assert new.validation_revision is None and new.reviewed_revision is None


def test_resolving_proposal_invalidates_review_of_exported_warnings():
    """Resolving proposal invalidates review of exported warnings."""
    state = ready("E")
    state.edit("N1.size_mm", "20")
    state.replay_next()
    state.replay_next()
    state.validate()
    state.review()
    revision = state.report_revision
    state.resolve_proposal(next(iter(state.proposals)), accept=False)
    assert state.reviewed_revision is None
    assert state.report_revision == revision + 1
    assert state.fields["N1.size_mm"].value == "20"
