"""A finalized report keeps its points, levels, recommendations and text when the rules change.

Signing already keeps the extraction, the template and the physician's values. Everything else
was computed again on every read with the rules of the running app: a later change of TI-RADS
points, TR thresholds or FNA/follow-up sizes changed the level, the recommendation and the
printed conclusion of reports that were already signed, and ``rules_version`` reported the
running rules instead of the ones the report was signed with.
"""

from app.domain.tirads.rules import SizeThresholds, TiradsRules
from app.schemas.reports import ReportCreate, ReportRead, ReportStatus, SegmentSource
from app.services.reports import ReportService, load_builtin_templates

LINES = [
    "thùy phải 1/3 giữa có nhân đặc giảm âm bờ đều trục song song không vôi hóa",
    "kích thước 18 nhân 15 nhân 12",
    "thùy trái 1/3 dưới có nhân hỗn hợp chủ yếu đặc đồng âm bờ đều kích thước 8 nhân 6 nhân 5",
]


def stricter(rules: TiradsRules) -> TiradsRules:
    """A later rule set under a new version: TR4 starts at 5 points, and FNA from 10 mm."""
    levels = [
        lvl.model_copy(update={"max_points": 4})
        if lvl.level == "TR3"
        else lvl.model_copy(update={"min_points": 5})
        if lvl.level == "TR4"
        else lvl
        for lvl in rules.tr_levels
    ]
    sizes = dict(rules.recommendations_mm)
    sizes["TR4"] = SizeThresholds(fna_min=10, follow_up_min=5)
    return rules.model_copy(
        update={
            "rules_version": rules.rules_version + "-later",
            "tr_levels": levels,
            "recommendations_mm": sizes,
        }
    )


def later_service(store, rules) -> ReportService:
    """The app restarted on the same database with the later rules."""
    return ReportService(store, stricter(rules), load_builtin_templates("data/templates"))


def new_case(service: ReportService) -> str:
    rid = service.create(ReportCreate(patient_id="p-demo-01", template_id="nodule")).id
    for line in LINES:
        service.add_segment(rid, line, SegmentSource.TYPED)
    return rid


def signed(view: ReportRead) -> tuple[object, ...]:
    """What the physician signed and must read again unchanged."""
    return (
        [n.model_dump() for n in view.nodules],
        [s.model_dump() for s in view.report.sections],
        sorted(i.code for i in view.issues),
        sorted(i.code for i in view.checklist),
        view.extraction.model_dump(),
        view.rules_version,
    )


def test_later_rules_change_the_recommendation_of_a_draft(service, store, rules):
    """Control: the stricter rules really change this case, so the tests below can see it."""
    rid = new_case(service)
    before = signed(service.get(rid))
    later = later_service(store, rules)
    after = signed(later.get(rid))
    assert after[0] != before[0]  # nodule assessments (level, recommendation)
    assert after[-1] != before[-1]  # rules version
    row = next(r for r in service.list_reports() if r.id == rid)
    assert next(r for r in later.list_reports() if r.id == rid).highest_tr != row.highest_tr


def test_finalized_report_keeps_its_assessment_and_text_when_the_rules_change(
    service, store, rules
):
    rid = new_case(service)
    before = signed(service.finalize(rid))

    after = later_service(store, rules).get(rid)

    assert after.status is ReportStatus.FINALIZED
    assert signed(after) == before


def test_case_list_and_patient_history_keep_the_signed_levels(service, store, rules):
    rid = new_case(service)
    service.finalize(rid)
    row = next(r for r in service.list_reports() if r.id == rid)
    study = next(s for s in service.patient_studies("p-demo-01") if s.id == rid)

    later = later_service(store, rules)

    assert next(r for r in later.list_reports() if r.id == rid) == row
    assert next(s for s in later.patient_studies("p-demo-01") if s.id == rid) == study


def test_printing_a_finalized_report_keeps_what_was_signed(service, store, rules):
    rid = new_case(service)
    before = signed(service.finalize(rid))
    later = later_service(store, rules)

    printed = later.mark_printed(rid)

    assert printed.printed_at is not None
    assert signed(printed) == before


def test_reopened_report_follows_the_later_rules_and_is_signed_again(service, store, rules):
    rid = new_case(service)
    first = signed(service.finalize(rid))
    later = later_service(store, rules)

    reopened = signed(later.reopen(rid))
    assert reopened != first  # the draft is read with the later rules
    second = signed(later.finalize(rid))

    assert second == reopened
    assert signed(service.get(rid)) == second  # kept again, now as signed the second time


def test_earlier_finalized_report_is_kept_as_it_reads_today(service, store, rules):
    rid = new_case(service)
    before = signed(service.finalize(rid))
    report = store.get_report(rid)
    report.state.finalized_view = None  # signed before the view was kept
    store.save_report(report)

    assert service.freeze_legacy_finalized_views() == 1
    assert signed(later_service(store, rules).get(rid)) == before
    assert "view_frozen" in [e.kind for e in service.events(rid)]
    assert service.freeze_legacy_finalized_views() == 0


def test_draft_has_no_kept_view(service, store):
    rid = new_case(service)
    assert store.get_report(rid).state.finalized_view is None
    service.finalize(rid)
    assert store.get_report(rid).state.finalized_view is not None
    service.reopen(rid)
    assert store.get_report(rid).state.finalized_view is None
