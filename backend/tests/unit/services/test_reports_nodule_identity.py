"""A manual edit must stay with the nodule it was made on (QA-01, nodule identity).

Nodule numbers are re-issued from the transcript on every read, while physician overrides
are stored under ``nodules.<number>.<field>``. These tests pin the behaviour the physician
expects, independent of how identity is implemented: an edit follows its nodule, never lands
on another one, and never changes another nodule's points, TR level or report text.
"""

from datetime import UTC, datetime

import pytest

from app.core.errors import NoduleMovedError
from app.schemas.findings import Override
from app.schemas.reports import (
    ConfirmationKind,
    OverrideWrite,
    ReportCreate,
    ReportRead,
    SegmentSource,
    SlmRecord,
)
from app.services.slm import transcript_hash

RIGHT = "thùy phải có nhân đặc đồng âm"
LEFT = "thùy trái có một nhân đặc tăng âm"
FULL_RIGHT = (
    "thùy phải có nhân đặc đồng âm, rộng hơn cao, bờ đều, không có vôi hóa, "
    "kích thước 10 x 8 x 7 mm"
)
FULL_LEFT = (
    "thùy trái có nhân đặc tăng âm, rộng hơn cao, bờ đều, không có vôi hóa, "
    "kích thước 12 x 9 x 8 mm"
)


def new_case(service) -> str:
    return service.create(ReportCreate(patient_id="p-demo-01", template_id="nodule")).id


def say(service, rid: str, text: str, source: SegmentSource = SegmentSource.TYPED) -> ReportRead:
    return service.add_segment(rid, text, source)


def segment_of(view: ReportRead, needle: str) -> str:
    return next(s.id for s in view.transcript if needle in s.text)


def nodule_at(view: ReportRead, lobe: str):
    return next(n for n in view.nodules if view.fields[f"nodules.{n.id}.lobe"].value == lobe)


def field(view: ReportRead, nodule, key: str):
    return view.fields[f"nodules.{nodule.id}.{key}"]


def set_value(service, rid: str, path: str, value) -> ReportRead:
    return service.set_override(rid, path, OverrideWrite(value=value))


def edit_at(service, rid: str, view: ReportRead, lobe: str, key: str, value) -> ReportRead:
    """Physician edit on the nodule currently in that lobe, as the UI sends it."""
    return set_value(service, rid, f"nodules.{nodule_at(view, lobe).id}.{key}", value)


def report_text(view: ReportRead) -> str:
    return "\n".join(line.text for sec in view.report.sections for line in sec.lines)


def assert_untouched(view: ReportRead, nodule, expected: str) -> None:
    """The nodule still has the value dictated for it, not a physician override."""
    f = field(view, nodule, "echogenicity")
    assert (f.value, f.status.value, f.overridden) == (expected, "suggested", False)


# -- the reported bug -------------------------------------------------------------------


def test_deleting_first_nodule_after_manual_edit_does_not_move_override_to_second(service):
    rid = new_case(service)
    say(service, rid, RIGHT)
    view = say(service, rid, LEFT)
    view = edit_at(service, rid, view, "right", "echogenicity", "hypoechoic")

    view = service.delete_segment(rid, segment_of(view, "thùy phải"))

    assert len(view.nodules) == 1
    left = nodule_at(view, "left")
    assert_untouched(view, left, "hyperechoic")
    assert left.assessment.tr_level == "TR3"


def test_deleting_first_nodule_keeps_tr_level_of_complete_second_nodule(service):
    rid = new_case(service)
    say(service, rid, FULL_RIGHT)
    view = say(service, rid, FULL_LEFT)
    assert nodule_at(view, "left").assessment.tr_status.value == "complete"
    view = edit_at(service, rid, view, "right", "echogenicity", "hypoechoic")

    view = service.delete_segment(rid, segment_of(view, "thùy phải"))

    left = nodule_at(view, "left")
    assert (left.assessment.tr_level, left.assessment.tr_status.value) == ("TR3", "complete")


def test_finalized_report_does_not_describe_second_nodule_with_first_nodule_edit(service):
    rid = new_case(service)
    say(service, rid, RIGHT)
    view = say(service, rid, LEFT)
    view = edit_at(service, rid, view, "right", "echogenicity", "hypoechoic")
    service.delete_segment(rid, segment_of(view, "thùy phải"))

    text = report_text(service.finalize(rid))

    assert "giảm âm" not in text
    assert "tăng âm" in text


def test_two_nodules_same_lobe_delete_first_does_not_move_override(service):
    rid = new_case(service)
    say(service, rid, "thùy phải có nhân đặc đồng âm")
    view = say(service, rid, "thùy phải có một nhân đặc tăng âm")
    first = view.nodules[0]
    view = set_value(service, rid, f"nodules.{first.id}.echogenicity", "hypoechoic")

    view = service.delete_segment(rid, segment_of(view, "đồng âm"))

    assert len(view.nodules) == 1
    assert_untouched(view, view.nodules[0], "hyperechoic")


def test_editing_one_sentence_with_two_nodules_does_not_move_override(service):
    rid = new_case(service)
    view = say(service, rid, f"{RIGHT}, {LEFT}")
    view = edit_at(service, rid, view, "right", "echogenicity", "hypoechoic")

    view = service.edit_segment(rid, view.transcript[0].id, LEFT)

    assert len(view.nodules) == 1
    assert_untouched(view, nodule_at(view, "left"), "hyperechoic")


def test_editing_sentence_so_nodule_is_no_longer_mentioned_does_not_move_override(service):
    rid = new_case(service)
    say(service, rid, RIGHT)
    view = say(service, rid, LEFT)
    view = edit_at(service, rid, view, "right", "echogenicity", "hypoechoic")

    view = service.edit_segment(rid, segment_of(view, "thùy phải"), "thùy phải bình thường")

    assert_untouched(view, nodule_at(view, "left"), "hyperechoic")


def test_removed_flag_does_not_hide_another_nodule_after_its_sentence_is_deleted(service):
    rid = new_case(service)
    say(service, rid, RIGHT)
    view = say(service, rid, LEFT)
    view = edit_at(service, rid, view, "right", "_removed", True)
    assert [view.fields[f"nodules.{n.id}.lobe"].value for n in view.nodules] == ["left"]

    view = service.delete_segment(rid, segment_of(view, "thùy phải"))

    assert [view.fields[f"nodules.{n.id}.lobe"].value for n in view.nodules] == ["left"]


# -- edit that keeps the same nodule: the override must stay (controls) ------------------


def test_editing_transcript_keeps_override_on_same_nodule(service):
    rid = new_case(service)
    say(service, rid, RIGHT)
    view = say(service, rid, LEFT)
    view = edit_at(service, rid, view, "left", "echogenicity", "hypoechoic")

    view = service.edit_segment(rid, segment_of(view, "thùy phải"), f"{RIGHT} bờ đều")

    f = field(view, nodule_at(view, "left"), "echogenicity")
    assert (f.value, f.status.value, f.overridden) == ("hypoechoic", "confirmed", True)
    assert_untouched(view, nodule_at(view, "right"), "isoechoic")


def test_appending_a_nodule_keeps_existing_override(service):
    rid = new_case(service)
    view = say(service, rid, LEFT)
    view = set_value(service, rid, f"nodules.{view.nodules[0].id}.echogenicity", "hypoechoic")

    view = say(service, rid, RIGHT)

    f = field(view, nodule_at(view, "left"), "echogenicity")
    assert (f.value, f.overridden) == ("hypoechoic", True)
    assert_untouched(view, nodule_at(view, "right"), "isoechoic")


def test_asr_segment_append_keeps_existing_override(service):
    rid = new_case(service)
    view = say(service, rid, LEFT)
    view = set_value(service, rid, f"nodules.{view.nodules[0].id}.echogenicity", "hypoechoic")

    view = say(service, rid, RIGHT, SegmentSource.ASR)

    f = field(view, nodule_at(view, "left"), "echogenicity")
    assert (f.value, f.overridden) == ("hypoechoic", True)


# -- a nodule inserted before an existing one ----------------------------------------------


def test_inserting_a_nodule_before_an_edited_one_keeps_the_edit_on_its_nodule(service):
    rid = new_case(service)
    say(service, rid, RIGHT)
    view = say(service, rid, LEFT)
    view = edit_at(service, rid, view, "left", "echogenicity", "hypoechoic")

    view = service.edit_segment(
        rid, segment_of(view, "thùy phải"), f"{RIGHT}, thùy phải có nhân nang"
    )

    assert len(view.nodules) == 3
    f = field(view, nodule_at(view, "left"), "echogenicity")
    assert (f.value, f.status.value, f.overridden) == ("hypoechoic", "confirmed", True)
    cystic = next(n for n in view.nodules if field(view, n, "composition").value == "cystic")
    assert field(view, cystic, "echogenicity").status.value != "confirmed"


# -- nodules added by hand or by a late SLM answer ----------------------------------------


def test_manual_nodule_is_not_merged_with_a_later_dictated_nodule(service):
    rid = new_case(service)
    view = say(service, rid, RIGHT)
    manual = new_nodule_id(view, add_manual_nodule(service, rid, view))
    set_value(service, rid, f"nodules.{manual}.echogenicity", "hyperechoic")

    view = say(service, rid, LEFT)

    assert len(view.nodules) == 3
    assert field(view, nodule_at(view, "left"), "echogenicity").status.value == "suggested"


def test_late_slm_nodule_is_not_merged_into_a_manual_nodule(service, store):
    other = new_case(service)
    say(service, other, RIGHT)
    slm_reads_two = say(service, other, LEFT).extraction

    rid = new_case(service)
    view = say(service, rid, RIGHT)
    manual = new_nodule_id(view, add_manual_nodule(service, rid, view))
    set_value(service, rid, f"nodules.{manual}.echogenicity", "hypoechoic")
    report = store.get_report(rid)
    report.state.slm = SlmRecord(
        transcript_hash=transcript_hash([s.text for s in report.state.transcript]),
        model="fake-slm",
        request_version="test",
        extraction=slm_reads_two,
        finished_at=datetime.now(UTC),
        duration_s=1.0,
    )
    store.save_report(report)

    view = service.get(rid)

    assert len(view.nodules) == 3
    assert field(view, nodule_at(view, "left"), "echogenicity").status.value != "confirmed"


# -- reports saved before nodules had an identity ------------------------------------------


def _legacy_override(store, rid: str, path: str, value: str, events: list[str]) -> None:
    """An override saved by the old code: no identity, only a path and its audit trail."""
    report = store.get_report(rid)
    report.state.overrides[path] = Override(value=value, at=datetime.now(UTC).isoformat())
    store.save_report(report)
    for kind in events:
        store.add_event(rid, kind, kind, {"path": path, "value": value})


def test_legacy_override_with_unchanged_transcript_still_applies(service, store):
    rid = new_case(service)
    say(service, rid, RIGHT)
    say(service, rid, LEFT)
    _legacy_override(store, rid, "nodules.1.echogenicity", "hypoechoic", ["override"])

    view = service.get(rid)

    f = field(view, nodule_at(view, "right"), "echogenicity")
    assert (f.value, f.status.value, f.overridden) == ("hypoechoic", "confirmed", True)
    assert_untouched(view, nodule_at(view, "left"), "hyperechoic")


def test_legacy_override_followed_by_a_deleted_sentence_is_not_applied_to_another_nodule(
    service, store
):
    rid = new_case(service)
    say(service, rid, LEFT)  # the right sentence was already deleted before this version
    _legacy_override(
        store, rid, "nodules.1.echogenicity", "hypoechoic", ["override", "segment_deleted"]
    )

    view = service.get(rid)

    assert_untouched(view, nodule_at(view, "left"), "hyperechoic")


# -- ids of nodules added by hand ---------------------------------------------------------


def add_manual_nodule(service, rid: str, view: ReportRead) -> ReportRead:
    """The physician's "add nodule": the server allocates the id."""
    return service.add_nodule(rid)


def new_nodule_id(before: ReportRead, after: ReportRead) -> int:
    (nid,) = {n.id for n in after.nodules} - {n.id for n in before.nodules}
    return nid


def test_legacy_add_request_with_a_client_chosen_id_gets_a_server_id(service):
    rid = new_case(service)
    view = say(service, rid, RIGHT)

    after = set_value(service, rid, "nodules.2._added", True)  # older UI builds send this

    assert new_nodule_id(view, after) >= 1000
    view = say(service, rid, LEFT)
    assert len(view.nodules) == 3


def test_adding_a_nodule_after_removing_the_last_one_creates_a_nodule(service):
    rid = new_case(service)
    view = say(service, rid, RIGHT)
    view = edit_at(service, rid, view, "right", "_removed", True)
    assert view.nodules == []

    view = add_manual_nodule(service, rid, view)

    assert len(view.nodules) == 1


def test_manual_nodule_id_is_not_reused_after_removal(service):
    rid = new_case(service)
    view = say(service, rid, RIGHT)
    view = add_manual_nodule(service, rid, view)
    first_manual = max(n.id for n in view.nodules)
    view = set_value(service, rid, f"nodules.{first_manual}._removed", True)

    view = add_manual_nodule(service, rid, view)

    assert len(view.nodules) == 2
    assert first_manual not in {n.id for n in view.nodules}


def test_legacy_override_and_deletion_with_the_same_timestamp_is_not_applied(service, store):
    rid = new_case(service)
    say(service, rid, LEFT)
    report = store.get_report(rid)
    store.add_event(rid, "segment_deleted", "segment_deleted", None)
    deleted_at = store.list_events(rid)[0].at  # coarse clocks give both the same time
    report.state.overrides["nodules.1.echogenicity"] = Override(
        value="hypoechoic", at=deleted_at.isoformat()
    )
    store.save_report(report)

    view = service.get(rid)

    assert_untouched(view, nodule_at(view, "left"), "hyperechoic")


# -- a screen drawn before the nodules were renumbered --------------------------------------

MID = "eo giáp có nhân đặc giảm âm"


def test_view_gives_each_nodule_an_anchor(service):
    rid = new_case(service)
    say(service, rid, RIGHT)
    view = say(service, rid, LEFT)
    added = service.add_nodule(rid)

    anchors = [n.anchor for n in added.nodules]
    assert all(anchors) and len(set(anchors)) == 3
    assert nodule_at(view, "right").anchor == nodule_at(added, "right").anchor


def test_write_from_a_stale_screen_is_refused_instead_of_landing_on_another_nodule(service):
    rid = new_case(service)
    say(service, rid, RIGHT)
    say(service, rid, MID)
    stale = say(service, rid, LEFT)
    service.delete_segment(rid, segment_of(stale, "thùy phải"))
    isthmus = nodule_at(stale, "isthmus")  # its number on the stale screen now names another

    with pytest.raises(NoduleMovedError):
        service.set_override(
            rid,
            f"nodules.{isthmus.id}.echogenicity",
            OverrideWrite(value="isoechoic", nodule_anchor=isthmus.anchor),
        )
    with pytest.raises(NoduleMovedError):
        service.clear_override(rid, f"nodules.{isthmus.id}.echogenicity", isthmus.anchor)

    view = service.get(rid)
    assert_untouched(view, nodule_at(view, "isthmus"), "hypoechoic")
    assert_untouched(view, nodule_at(view, "left"), "hyperechoic")


def test_write_with_the_current_anchor_is_accepted(service):
    rid = new_case(service)
    view = say(service, rid, RIGHT)
    right = nodule_at(view, "right")

    view = service.set_override(
        rid,
        f"nodules.{right.id}.echogenicity",
        OverrideWrite(value="hypoechoic", nodule_anchor=right.anchor),
    )

    assert field(view, nodule_at(view, "right"), "echogenicity").value == "hypoechoic"


def test_write_on_a_nodule_that_left_the_transcript_is_refused_with_its_anchor(service):
    rid = new_case(service)
    stale = say(service, rid, RIGHT)
    right = nodule_at(stale, "right")
    service.delete_segment(rid, segment_of(stale, "thùy phải"))

    with pytest.raises(NoduleMovedError):
        service.set_override(
            rid,
            f"nodules.{right.id}.echogenicity",
            OverrideWrite(value="hypoechoic", nodule_anchor=right.anchor),
        )


# -- an orphaned value and a nodule that now has its number ---------------------------------


def orphan_right_then_number_left_as_one(service) -> tuple[str, ReportRead]:
    """Right nodule edited, its sentence deleted: the left nodule now has number 1."""
    rid = new_case(service)
    say(service, rid, RIGHT)
    view = say(service, rid, LEFT)
    edit_at(service, rid, view, "right", "echogenicity", "hypoechoic")
    view = service.delete_segment(rid, segment_of(view, "thùy phải"))
    assert nodule_at(view, "left").id == 1
    return rid, view


def orphan_codes(view: ReportRead) -> list[str]:
    return [i.code for i in view.issues if i.code == "OVERRIDE_ORPHANED"]


def test_editing_the_nodule_that_took_the_number_keeps_the_orphaned_value(service):
    rid, view = orphan_right_then_number_left_as_one(service)

    view = edit_at(service, rid, view, "left", "echogenicity", "isoechoic")

    assert field(view, nodule_at(view, "left"), "echogenicity").value == "isoechoic"
    assert orphan_codes(view) == ["OVERRIDE_ORPHANED"]
    stored = service._store.get_report(rid).state.overrides
    assert sorted(ov.value for ov in stored.values()) == ["hypoechoic", "isoechoic"]


def test_clearing_the_nodule_that_took_the_number_keeps_the_orphaned_value(service):
    rid, view = orphan_right_then_number_left_as_one(service)
    view = edit_at(service, rid, view, "left", "echogenicity", "isoechoic")

    view = service.clear_override(rid, "nodules.1.echogenicity")

    assert_untouched(view, nodule_at(view, "left"), "hyperechoic")
    assert orphan_codes(view) == ["OVERRIDE_ORPHANED"]


def test_confirming_suggestions_keeps_the_orphaned_value(service):
    rid, _ = orphan_right_then_number_left_as_one(service)

    view = service.confirm(rid, ConfirmationKind.SUGGESTIONS)

    left = field(view, nodule_at(view, "left"), "echogenicity")
    assert (left.value, left.status.value) == ("hyperechoic", "confirmed")
    assert orphan_codes(view) == ["OVERRIDE_ORPHANED"]


def test_restored_sentence_gets_its_orphaned_value_back_after_the_number_was_reused(service):
    rid = new_case(service)
    say(service, rid, RIGHT)
    view = say(service, rid, LEFT)
    edit_at(service, rid, view, "right", "echogenicity", "hypoechoic")
    right_segment = segment_of(view, "thùy phải")
    view = service.edit_segment(rid, right_segment, "thùy phải bình thường")
    edit_at(service, rid, view, "left", "echogenicity", "isoechoic")

    view = service.edit_segment(rid, right_segment, RIGHT)

    assert field(view, nodule_at(view, "right"), "echogenicity").value == "hypoechoic"
    assert field(view, nodule_at(view, "left"), "echogenicity").value == "isoechoic"
    assert orphan_codes(view) == []
