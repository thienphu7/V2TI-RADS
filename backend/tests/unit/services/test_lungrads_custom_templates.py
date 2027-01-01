"""Lung-RADS templates physicians make: what they may change, and what stays the pack's."""

from typing import Any

import pytest

from app.core.errors import TemplateInvalidError, TemplateReadOnlyError
from app.domain.lungrads.render import DEFAULT_PHRASES
from app.domain.lungrads.template import LungBlockType, LungReportTemplate, LungTemplateKind
from app.forms import load_form_packs
from app.schemas.reports import OverrideWrite, ReportCreate, ReportRead
from app.schemas.templates import LungTemplateWrite, TemplateWrite
from app.services.reports import ReportService, load_builtin_templates

V2022, V2026 = "lungrads-2022", "lungrads-2026"


@pytest.fixture
def lung(store, rules) -> ReportService:
    forms = load_form_packs("data/forms", ["tirads-acr-2017", V2022, V2026])
    return ReportService(
        store, rules, load_builtin_templates(), forms=forms, allow_draft_forms=True
    )


def written(service: ReportService, form_id: str = V2022, **changes: Any) -> LungTemplateWrite:
    """A copy of the form's normal template, as the editor sends it."""
    source = next(t for t in service.list_templates(form_id) if t.kind == "normal")
    body = {**source.model_dump(exclude={"id", "builtin", "phrases"}), "name": "Mẫu của khoa"}
    return LungTemplateWrite.model_validate({**body, **changes})


def report(service: ReportService, template_id: str, form_id: str = V2022) -> ReportRead:
    body = ReportCreate(patient_id="p-demo-01", template_id=template_id, form_id=form_id)
    return service.create(body)


def text(view: ReportRead, key: str) -> str:
    section = next(s for s in view.report.sections if s.key == key)
    return "\n".join(line.text for line in section.lines)


def test_a_report_prints_what_the_template_says(lung) -> None:
    body = written(lung, technique="Chụp CLVT liều thấp.", phrases={"heart": "bóng tim không to."})
    blocks = [b for b in body.blocks if b.type is not LungBlockType.HEART]
    heart = next(b for b in body.blocks if b.type is LungBlockType.HEART)
    custom = {"type": "custom", "text": "Đã hội chẩn."}
    body = written(
        lung,
        technique=body.technique,
        phrases=body.phrases,
        blocks=[
            heart.model_copy(update={"label": "Tim"}).model_dump(),
            custom,
            *(b.model_dump() for b in blocks),
        ],
    )
    saved = lung.save_template(body)
    assert isinstance(saved, LungReportTemplate)
    assert (saved.builtin, saved.form_id) == (False, V2022)
    view = report(lung, saved.id)
    assert text(view, "technique").startswith("Chụp CLVT liều thấp.")
    # the renderer ends the sentence, so the one typed is not printed twice
    assert text(view, "description").startswith("Tim: bóng tim không to.\nĐã hội chẩn.\n")
    assert saved.id in {t.id for t in lung.list_templates(V2022)}
    assert saved.id not in {t.id for t in lung.list_templates(V2026)}


def test_a_finding_prints_even_when_its_block_is_off(lung) -> None:
    body = written(lung)
    off = [b.model_copy(update={"enabled": False}).model_dump() for b in body.blocks]
    view = report(lung, lung.save_template(written(lung, blocks=off)).id)
    assert text(view, "description") == ""
    view = lung.set_override(view.id, "pleura.findings", OverrideWrite(value=["effusion"]))
    assert text(view, "description") == "Màng phổi: tràn dịch màng phổi."


def test_each_line_of_a_free_text_block_is_a_line(lung) -> None:
    custom = {"type": "custom", "text": "Đã hội chẩn.\n\nHẹn khám lại."}
    blocks = [custom, *(b.model_dump() for b in written(lung).blocks)]
    view = report(lung, lung.save_template(written(lung, blocks=blocks)).id)
    section = next(s for s in view.report.sections if s.key == "description")
    assert [line.text for line in section.lines[:2]] == ["Đã hội chẩn.", "Hẹn khám lại."]


def test_every_block_of_the_form_must_be_in_the_template(lung) -> None:
    blocks = [b.model_dump() for b in written(lung).blocks if b.type is not LungBlockType.PLEURA]
    with pytest.raises(TemplateInvalidError, match="pleura"):
        lung.save_template(written(lung, blocks=blocks))


@pytest.mark.parametrize(
    "key",
    [
        "category_version",
        "management_4A",
        "aorta_reference",
        "pulmonary_artery_reference",
        "pet_ct_negative",
        "nonsense",
    ],
)
def test_clinical_wording_cannot_be_changed(lung, key: str) -> None:
    with pytest.raises(TemplateInvalidError, match=key):
        lung.save_template(written(lung, phrases={key: "khác"}))


def test_an_empty_sentence_is_refused(lung) -> None:
    with pytest.raises(TemplateInvalidError, match="heart"):
        lung.save_template(written(lung, phrases={"heart": " . "}))


def test_only_changed_sentences_are_kept(lung) -> None:
    same = {"heart": DEFAULT_PHRASES["heart"], "bones": "không thấy tổn thương"}
    assert lung.save_template(written(lung, phrases=same)).phrases == {
        "bones": "không thấy tổn thương"
    }


@pytest.mark.parametrize(("form_id", "version"), [(V2022, "2022"), (V2026, "2026")])
def test_the_printed_version_is_the_forms(lung, form_id: str, version: str) -> None:
    saved = lung.save_template(written(lung, form_id))
    rid = report(lung, saved.id, form_id).id
    view = lung.set_override(rid, "impression.category", OverrideWrite(value="1"))
    assert f"dựa trên Lung-RADS phiên bản {version}" in text(view, "conclusion")


def test_a_normal_template_moves_to_the_nodule_one_when_a_nodule_is_added(lung) -> None:
    normal = lung.save_template(written(lung))
    assert lung.add_nodule(report(lung, normal.id).id).template_id == "lungrads-nodule"
    other = lung.save_template(written(lung, kind=LungTemplateKind.CUSTOM))
    assert lung.add_nodule(report(lung, other.id).id).template_id == other.id


def test_a_template_stays_with_its_form(lung) -> None:
    saved = lung.save_template(written(lung))
    with pytest.raises(TemplateInvalidError):
        lung.save_template(written(lung, V2026), saved.id)
    tirads = TemplateWrite(name="x", technique="x", blocks=[])
    with pytest.raises(TemplateInvalidError):
        lung.save_template(tirads, saved.id)
    with pytest.raises(TemplateInvalidError):
        lung.save_template(tirads.model_copy(update={"form_id": V2022}))


def test_the_packs_templates_stay_read_only(lung) -> None:
    with pytest.raises(TemplateReadOnlyError):
        lung.save_template(written(lung), "lungrads-normal")
    with pytest.raises(TemplateReadOnlyError):
        lung.delete_template("lungrads-nodule")


def test_a_stored_template_with_a_key_of_a_later_version_is_still_read(store, lung) -> None:
    saved = lung.save_template(written(lung))
    later = {**saved.model_dump(mode="json"), "later": 1}
    later["blocks"][0]["later"] = 1
    assert LungReportTemplate.model_validate(later) == saved
