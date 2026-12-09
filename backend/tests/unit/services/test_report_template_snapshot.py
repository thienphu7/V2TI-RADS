"""A finalized report keeps the content it was signed with (QA-02).

Reports are rendered on every read. Before this fix the renderer always used the current
version of the report's template, so editing a custom template changed reports that were
already finalized, and deleting it made those reports (and the whole case list) unreadable.
"""

import pytest

from app.adapters.storage import migrations
from app.adapters.storage.sql import SqlStore
from app.core.errors import ReportTemplateMissingError
from app.schemas.reports import ReportCreate, ReportRead, SegmentSource
from app.schemas.templates import TemplateBlock, TemplateWrite
from app.services.reports import ReportService, load_builtin_templates
from app.services.seed import PATIENTS

FULL = [
    "thùy phải kích thước 11 17 59",
    "thùy trái 14 nhân 9 nhân 38",
    "thùy trái 1 phần 3 giữa có nhân đặc tăng âm",
    "bờ đều giới hạn rõ trục song song bên trong có vôi hóa thô",
    "KT 11 chấm 3 nhân 10 chấm 3 nhân 9 chấm 2 tirads 4",
    "hai bên không thấy hạch bệnh lý",
    "kết luận nhân tăng âm thùy trái T4",
]


def template_body(service: ReportService, marker: str) -> TemplateWrite:
    """Built-in nodule template plus one custom description line carrying the marker."""
    base = service.get_template("nodule")
    return TemplateWrite(
        name="QA-02",
        technique=base.technique,
        phrases=dict(base.phrases),
        blocks=[
            *base.blocks,
            TemplateBlock(type="custom", title="Kiểm thử", enabled=True, text=marker),
        ],
    )


def new_case(service: ReportService, template_id: str, *lines: str) -> str:
    rid = service.create(ReportCreate(patient_id="p-demo-01", template_id=template_id)).id
    for line in lines:
        service.add_segment(rid, line, SegmentSource.TYPED)
    return rid


def text_of(view: ReportRead) -> str:
    return "\n".join(line.text for sec in view.report.sections for line in sec.lines)


def signed(view: ReportRead) -> tuple[object, ...]:
    """What must not change once a report is finalized."""
    return (
        [s.model_dump() for s in view.report.sections],
        view.status,
        view.finalized_at,
    )


def finalized_on_custom_template(service: ReportService) -> tuple[str, str, tuple[object, ...]]:
    tid = service.save_template(template_body(service, "QA-V1")).id
    rid = new_case(service, tid, *FULL)
    view = service.finalize(rid)
    assert "QA-V1" in text_of(view)
    return tid, rid, signed(view)


def test_finalized_report_keeps_its_content_when_its_template_is_updated(service):
    tid, a, before = finalized_on_custom_template(service)
    control = new_case(service, "nodule", *FULL)

    service.save_template(template_body(service, "QA-V2"), tid)

    after = service.get(a)
    assert signed(after) == before
    assert "QA-V2" not in text_of(after)
    assert {a, control} <= {r.id for r in service.list_reports()}


def test_finalized_report_keeps_its_content_when_its_template_is_deleted(service):
    tid, a, before = finalized_on_custom_template(service)
    control = new_case(service, "nodule", *FULL)
    draft = new_case(service, tid, *FULL)  # a draft still on the template when it is deleted

    service.delete_template(tid)

    assert tid not in {t.id for t in service.list_templates()}
    assert signed(service.get(a)) == before
    assert {a, control, draft} <= {r.id for r in service.list_reports()}
    assert "QA-V1" in text_of(service.get(draft))
    assert service.get(control).status.value == "draft"


def test_draft_report_follows_its_template_update(service):
    tid = service.save_template(template_body(service, "QA-V1")).id
    draft = new_case(service, tid, *FULL)
    assert "QA-V1" in text_of(service.get(draft))

    service.save_template(template_body(service, "QA-V2"), tid)

    view = service.get(draft)
    assert "QA-V2" in text_of(view)
    assert "QA-V1" not in text_of(view)


def test_finalized_report_is_unchanged_after_restart_with_the_same_database(tmp_path, rules):
    db_url = f"sqlite:///{(tmp_path / 'cases.sqlite3').as_posix()}"

    def start() -> tuple[SqlStore, ReportService]:
        store = SqlStore.from_url(db_url)
        migrations.upgrade(store.engine)
        for p in PATIENTS:
            store.save_patient(p)
        return store, ReportService(store, rules, load_builtin_templates("data/templates"))

    store, service = start()
    tid, a, before = finalized_on_custom_template(service)
    service.save_template(template_body(service, "QA-V2"), tid)
    store.close()

    store, service = start()
    assert signed(service.get(a)) == before
    service.delete_template(tid)
    store.close()

    store, service = start()
    assert signed(service.get(a)) == before
    assert a in {r.id for r in service.list_reports()}
    store.close()


def test_reopened_report_is_finalized_again_with_its_new_content(service):
    tid, a, _ = finalized_on_custom_template(service)
    service.reopen(a)
    service.set_section_edit(a, "conclusion", "Kết luận sửa lại QA-EDIT")
    second = service.finalize(a)
    assert "QA-EDIT" in text_of(second)
    resigned = signed(second)

    service.save_template(template_body(service, "QA-V3"), tid)

    after = service.get(a)
    assert signed(after) == resigned
    assert "QA-V3" not in text_of(after)


# -- reports finalized before template copies were kept -----------------------------------


def make_legacy(store: SqlStore, rid: str) -> None:
    """Remove the template copy, as in a report finalized by the code before this fix."""
    report = store.get_report(rid)
    report.state.template_snapshot = None
    report.state.finalized_view = None  # kept views came later still
    store.save_report(report)


def test_earlier_finalized_report_is_frozen_with_its_current_template(service, store):
    tid, a, before = finalized_on_custom_template(service)
    make_legacy(store, a)

    assert service.freeze_legacy_finalized_templates() == 1
    service.save_template(template_body(service, "QA-V2"), tid)

    assert signed(service.get(a)) == before
    assert "template_frozen" in [e.kind for e in service.events(a)]
    assert service.freeze_legacy_finalized_templates() == 0


def test_earlier_finalized_report_without_its_template_stays_in_lists(service, store):
    tid, a, _ = finalized_on_custom_template(service)
    make_legacy(store, a)
    control = new_case(service, "nodule", *FULL)
    service.delete_template(tid)

    assert service.freeze_legacy_finalized_templates() == 0
    rows = {r.id: r for r in service.list_reports()}
    assert {a, control} <= set(rows)
    assert (rows[a].nodule_count, rows[a].highest_tr) == (1, "TR4")
    with pytest.raises(ReportTemplateMissingError):
        service.get(a)
    assert service.get(control).id == control
    study = next(s for s in service.patient_studies("p-demo-01") if s.id == a)
    assert (study.nodule_count, study.conclusion) == (1, [])
