"""A finalized report keeps the findings it was signed with when the extraction rules change.

Findings are rebuilt from the transcript on every read. Signing confirms every value that was
suggested, but a field left empty at signing and the list of nodules were still derived again,
so a lexicon change (an ASR spelling read as TI-RADS, a line read as a new nodule) changed
reports that were already finalized: new "suggested" values, new nodules and new warnings.
"""

from collections.abc import Sequence

from app.domain.common.extraction_result import ExtractionResult, SegmentInput
from app.domain.tirads.dictation.extraction import extract
from app.schemas.reports import ReportCreate, ReportRead, ReportStatus, SegmentSource
from app.services.reports import ReportService, load_builtin_templates

# "xyzrads" and "qqq" stand for ASR spellings today's rules do not read; the "new rules" below
# read them as TI-RADS and as the start of a nodule.
LINES = [
    "thùy phải 1/3 giữa có nhân đặc giảm âm bờ đều trục song song không vôi hóa",
    "kích thước 12 nhân 11 nhân 9 xyzrads bốn",
    "thùy trái qqq đặc đồng âm bờ đều kích thước 8 nhân 6 nhân 5",
]


def newer_rules(segments: Sequence[SegmentInput], extra=None) -> ExtractionResult:
    """Today's extractor with two more spellings, as a later lexicon would read them."""
    renamed = [
        SegmentInput(s.id, s.text.replace("xyzrads", "tirads").replace("qqq", "có nhân"), s.at)
        for s in segments
    ]
    return extract(renamed, extra) if extra is not None else extract(renamed)


def later_service(store, rules) -> ReportService:
    """The app restarted on the same database with newer extraction rules."""
    return ReportService(
        store, rules, load_builtin_templates("data/templates"), extractor=newer_rules
    )


def new_case(service: ReportService) -> str:
    rid = service.create(ReportCreate(patient_id="p-demo-01", template_id="nodule")).id
    for line in LINES:
        service.add_segment(rid, line, SegmentSource.TYPED)
    return rid


def signed(view: ReportRead) -> tuple[object, ...]:
    """What must not change once a report is finalized."""
    return (
        {path: (f.value, f.status) for path, f in view.fields.items()},
        [n.id for n in view.nodules],
        sorted(i.code for i in view.issues),
        [s.model_dump() for s in view.report.sections],
        view.extraction.model_dump(),
    )


def test_finalized_report_keeps_its_findings_when_the_rules_change(service, store, rules):
    rid = new_case(service)
    before = signed(service.finalize(rid))
    row = next(r for r in service.list_reports() if r.id == rid)
    assert service.get(rid).fields["nodules.1.physician_tirads"].value is None

    later = later_service(store, rules)
    after = later.get(rid)

    assert after.status is ReportStatus.FINALIZED
    assert signed(after) == before
    assert next(r for r in later.list_reports() if r.id == rid) == row  # the case list too


def test_draft_follows_the_newer_rules(service, store, rules):
    rid = new_case(service)
    view = later_service(store, rules).get(rid)
    assert view.fields["nodules.1.physician_tirads"].value == "TR4"
    assert len(view.nodules) == 2


def test_reopened_report_follows_the_newer_rules_and_is_signed_again(service, store, rules):
    rid = new_case(service)
    service.finalize(rid)
    later = later_service(store, rules)

    reopened = later.reopen(rid)
    assert reopened.fields["nodules.1.physician_tirads"].value == "TR4"
    second = signed(later.finalize(rid))

    assert signed(service.get(rid)) == second  # frozen again, now with what was signed second


def test_earlier_finalized_report_is_frozen_with_the_current_rules(service, store, rules):
    rid = new_case(service)
    before = signed(service.finalize(rid))
    report = store.get_report(rid)
    report.state.finalized_extraction = None  # finalized before the extraction was kept
    store.save_report(report)

    assert service.freeze_legacy_finalized_extractions() == 1
    assert signed(later_service(store, rules).get(rid)) == before
    assert "extraction_frozen" in [e.kind for e in service.events(rid)]
    assert service.freeze_legacy_finalized_extractions() == 0
