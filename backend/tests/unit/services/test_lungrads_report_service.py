"""A Lung-RADS case is printed by the pack's renderer with the pack's templates (PR #92, #97)."""

import pytest

from app.core.errors import TemplateNotFoundError, TemplateReadOnlyError
from app.domain.report.lungrads_template import LungReportTemplate
from app.forms import load_form_packs
from app.schemas.assessment import ReportDocument, SpanStatus
from app.schemas.reports import (
    ConfirmationKind,
    OverrideWrite,
    ReportCreate,
    ReportRead,
    ReportUpdate,
)
from app.schemas.templates import TemplateKind, TemplateWrite
from app.services.reports import ReportService, load_builtin_templates

FORMS = ["tirads-acr-2017", "lungrads-2022"]
LUNG = "lungrads-2022"


@pytest.fixture
def lung(store, rules) -> ReportService:
    forms = load_form_packs("data/forms", FORMS)
    return ReportService(
        store, rules, load_builtin_templates("data/templates"), forms=forms, allow_draft_forms=True
    )


def new_case(service: ReportService, template_id: str = "lungrads-nodule") -> str:
    body = ReportCreate(patient_id="p-demo-01", template_id=template_id, form_id=LUNG)
    return service.create(body).id


def text(doc: ReportDocument, key: str) -> str:
    section = next(s for s in doc.sections if s.key == key)
    return "\n".join(line.text for line in section.lines)


def solid_nodule(service: ReportService, rid: str, long_mm: float, short_mm: float) -> ReportRead:
    """Baseline exam with one solid nodule in the right upper lobe."""
    service.set_override(rid, "exam.comparison", OverrideWrite(value="none"))
    service.set_override(rid, "lungs.nodule_count", OverrideWrite(value="single"))
    nodule = service.add_nodule(rid).nodules[-1]
    p = f"nodules.{nodule.id}"
    for path, value in (
        (f"{p}.attenuation", "solid"),
        (f"{p}.lobe", "right_upper"),
        (f"{p}.size", {"long_mm": long_mm, "short_mm": short_mm}),
    ):
        service.set_override(rid, path, OverrideWrite(value=value, nodule_anchor=nodule.anchor))
    return service.get(rid)


def test_the_lung_form_offers_the_pack_templates_only(lung) -> None:
    ids = {t.id for t in lung.list_templates(LUNG)}
    assert ids == {"lungrads-normal", "lungrads-nodule"}
    assert all(isinstance(t, LungReportTemplate) for t in lung.list_templates(LUNG))
    tirads = {t.id for t in lung.list_templates("tirads-acr-2017")}
    assert not tirads & ids and "lungrads_screening" not in tirads


def test_a_lung_case_cannot_use_a_tirads_template(lung) -> None:
    with pytest.raises(TemplateNotFoundError):
        new_case(lung, "normal")


def test_lung_templates_are_read_only(lung) -> None:
    body = TemplateWrite(name="x", kind=TemplateKind.CUSTOM, technique="x", blocks=[], form_id=LUNG)
    with pytest.raises(TemplateReadOnlyError):
        lung.save_template(body)
    with pytest.raises(TemplateReadOnlyError):
        lung.save_template(body, "lungrads-nodule")
    with pytest.raises(TemplateReadOnlyError):
        lung.delete_template("lungrads-normal")


def test_the_nodule_is_printed_with_its_two_axes_and_mean_diameter(lung) -> None:
    rid = new_case(lung)
    doc = solid_nodule(lung, rid, 9, 7).report
    assert "kích thước ~ 9 x 7 mm (đường kính trung bình ~ 8 mm)" in text(doc, "description")
    assert "Tổng liều tia DLP" in text(doc, "technique")


def test_the_engine_category_is_printed_as_a_suggestion(lung) -> None:
    rid = new_case(lung)
    doc = solid_nodule(lung, rid, 9, 7).report
    conclusion = text(doc, "conclusion")
    assert "phân loại Lung-RADS 4A" in conclusion
    assert "4AS" not in conclusion  # S is the physician's flag, never printed from a suggestion
    spans = [sp for s in doc.sections for line in s.lines for sp in line.spans]
    category = next(sp for sp in spans if sp.field == "impression.category")
    assert (category.text, category.status) == ("4A", SpanStatus.SUGGESTED)
    assert "CLVT liều thấp sau 3 tháng" in conclusion


def test_an_incomplete_exam_prints_no_category(lung) -> None:
    rid = new_case(lung)
    view = lung.get(rid)
    assert view.lungrads is not None and view.lungrads.complete is False
    assert "[phân loại Lung-RADS?]" in text(view.report, "conclusion")


def test_the_physicians_category_and_s_are_printed(lung) -> None:
    rid = new_case(lung)
    solid_nodule(lung, rid, 9, 7)
    lung.set_override(rid, "impression.category", OverrideWrite(value="3"))
    doc = lung.set_override(rid, "incidental.significant", OverrideWrite(value=True)).report
    assert "phân loại Lung-RADS 3S" in text(doc, "conclusion")


def test_a_normal_case_moves_to_the_nodule_template_when_a_nodule_is_added(lung) -> None:
    rid = new_case(lung, "lungrads-normal")
    view = lung.add_nodule(rid)
    assert view.template_id == "lungrads-nodule"
    assert view.template_switch is not None
    assert view.template_switch.from_template_id == "lungrads-normal"


def test_a_template_the_physician_picks_is_kept(lung) -> None:
    rid = new_case(lung, "lungrads-nodule")
    lung.update(rid, ReportUpdate(template_id="lungrads-normal"))
    assert lung.add_nodule(rid).template_id == "lungrads-normal"


def test_a_signed_lung_report_keeps_its_template(lung, store) -> None:
    rid = new_case(lung, "lungrads-normal")
    lung.set_override(rid, "exam.comparison", OverrideWrite(value="none"))
    lung.set_override(rid, "lungs.nodule_count", OverrideWrite(value="none"))
    signed = lung.finalize(rid)
    stored = store.get_report(rid)
    assert stored is not None and stored.state.lung_template_snapshot is not None
    assert stored.state.lung_template_snapshot.id == "lungrads-normal"
    assert stored.state.template_snapshot is None
    assert lung.get(rid).report == signed.report


def test_the_default_phrases_of_a_lung_report_can_be_confirmed(lung) -> None:
    rid = new_case(lung, "lungrads-normal")
    assert "pleura" in lung.get(rid).report.defaults_in_use

    view = lung.confirm(rid, ConfirmationKind.DEFAULTS)

    assert view.report.defaults_in_use == []
    assert "DEFAULTS_UNCONFIRMED" not in {i.code for i in view.issues}
    assert "màng phổi" in lung.events(rid)[0].summary  # named as the reminder names it
