"""The case service with Lung-RADS: draft-pack signing, the rules never read the transcript."""

import pytest

from app.core.errors import FinalizationBlockedError
from app.forms import load_form_packs
from app.schemas.reports import OverrideWrite, ReportCreate, SegmentSource
from app.services.reports import ReportService, load_builtin_templates

FORMS = ["tirads-acr-2017", "lungrads-2022"]


def lung_service(store, rules, **kw) -> ReportService:
    forms = load_form_packs("data/forms", FORMS)
    return ReportService(store, rules, load_builtin_templates("data/templates"), forms=forms, **kw)


def new_case(service: ReportService) -> str:
    body = ReportCreate(
        patient_id="p-demo-01", template_id="lungrads_screening", form_id="lungrads-2022"
    )
    return service.create(body).id


def fill(service: ReportService, rid: str) -> None:
    service.set_override(rid, "exam.comparison", OverrideWrite(value="none"))
    service.set_override(rid, "lungs.nodule_count", OverrideWrite(value="none"))


def test_a_draft_pack_is_not_signed_on_a_hospital_deployment(store, rules) -> None:
    service = lung_service(store, rules)
    rid = new_case(service)
    fill(service, rid)
    view = service.get(rid)
    assert [i.code for i in view.issues if i.severity == "error"] == ["FORM_DRAFT"]
    with pytest.raises(FinalizationBlockedError):
        service.finalize(rid)


def test_a_draft_pack_is_signed_outside_hospital_deployments(store, rules) -> None:
    service = lung_service(store, rules, allow_draft_forms=True)
    rid = new_case(service)
    fill(service, rid)
    assert service.finalize(rid).lungrads.category == "1"


def test_tirads_reports_are_signed_whatever_the_flag(service) -> None:
    rid = service.create(ReportCreate(patient_id="p-demo-01", template_id="normal")).id
    assert "FORM_DRAFT" not in [i.code for i in service.get(rid).issues]


def test_the_rules_never_read_a_lung_transcript(store, rules) -> None:
    calls = []

    def spy(segments, extra=()):
        calls.append(segments)
        raise AssertionError("the TI-RADS rules read a Lung-RADS transcript")

    forms = load_form_packs("data/forms", FORMS)
    service = ReportService(
        store, rules, load_builtin_templates("data/templates"), extractor=spy, forms=forms
    )
    rid = new_case(service)
    service.add_segment(rid, "nốt đặc thùy trên phổi phải 9 x 7 mm", SegmentSource.TYPED)
    service.get(rid)
    service.list_reports()
    assert calls == []
