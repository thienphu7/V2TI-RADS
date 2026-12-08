"""A report records the form (RADS system and its version) it was made with."""

from pathlib import Path

import pytest

from app.core.errors import FormNotEnabledError, TemplateNotFoundError
from app.forms import load_form_packs
from app.schemas.reports import ReportCreate, ReportStatus, SegmentSource, StoredReport
from app.schemas.templates import TemplateWrite
from app.services.reports import ReportService, load_builtin_templates
from tests.unit.services.test_report_frozen_view import LINES


def new(service: ReportService, **kw: str) -> str:
    return service.create(ReportCreate(patient_id="p-demo-01", template_id="nodule", **kw)).id


def test_a_new_report_is_made_with_the_default_form(service, store) -> None:
    rid = new(service)
    view = service.get(rid)
    assert (view.form_id, view.form_version) == ("tirads-acr-2017", "1.0")
    stored = store.get_report(rid)
    assert (stored.form_id, stored.form_version) == ("tirads-acr-2017", "1.0")


def test_the_form_can_be_named(service) -> None:
    assert service.get(new(service, form_id="tirads-acr-2017")).form_id == "tirads-acr-2017"


def test_a_form_that_is_not_enabled_opens_no_report(service, store) -> None:
    before = len(store.list_reports())
    with pytest.raises(FormNotEnabledError):
        new(service, form_id="lungrads-2022")
    assert len(store.list_reports()) == before


def test_reports_made_before_forms_existed_are_tirads(service, store) -> None:
    rid = new(service)
    body = store.get_report(rid).model_dump(mode="json")
    del body["form_id"], body["form_version"]
    legacy = StoredReport.model_validate(body)
    assert (legacy.form_id, legacy.form_version) == ("tirads-acr-2017", "1.0")


def test_case_list_rows_name_the_form(service) -> None:
    rid = new(service)
    row = next(r for r in service.list_reports() if r.id == rid)
    assert (row.form_id, row.form_version) == ("tirads-acr-2017", "1.0")


def test_a_finalized_report_keeps_its_form(service) -> None:
    rid = new(service)
    for line in LINES:
        service.add_segment(rid, line, SegmentSource.TYPED)
    service.finalize(rid)
    view = service.get(rid)
    assert view.status is ReportStatus.FINALIZED
    assert (view.form_id, view.form_version) == ("tirads-acr-2017", "1.0")


def test_the_service_uses_the_enabled_forms(store, rules, tmp_path: Path) -> None:
    pack = tmp_path / "x-rads"
    pack.mkdir()
    (pack / "pack.yaml").write_text(
        'id: x-rads\nversion: "0.1"\ntitle: X\nclassification: X-RADS\n'
        'standard: {name: X, version: "2026"}\nmodality: US\n',
        encoding="utf-8",
    )
    forms = load_form_packs(tmp_path, ["x-rads"])
    service = ReportService(store, rules, load_builtin_templates("data/templates"), forms=forms)
    nodule = service.get_template("nodule")
    x_tpl = service.save_template(
        TemplateWrite(name="X", form_id="x-rads", technique=nodule.technique, blocks=nodule.blocks)
    )
    assert service.list_templates("x-rads") == [x_tpl]
    view = service.get(
        service.create(ReportCreate(patient_id="p-demo-01", template_id=x_tpl.id)).id
    )
    assert (view.form_id, view.form_version) == ("x-rads", "0.1")
    with pytest.raises(FormNotEnabledError):
        new(service, form_id="tirads-acr-2017")


def test_a_report_takes_a_template_of_its_own_form(service) -> None:
    # TI-RADS templates do not open a report of another form (and the other way round)
    nodule = service.get_template("nodule")
    other = service.save_template(
        TemplateWrite(name="X", form_id="x-rads", technique=nodule.technique, blocks=nodule.blocks)
    )
    with pytest.raises(TemplateNotFoundError):
        service.create(ReportCreate(patient_id="p-demo-01", template_id=other.id))


def test_a_template_belongs_to_a_form(service) -> None:
    # built-in and custom templates made before forms existed are TI-RADS templates
    assert {t.form_id for t in service.list_templates()} == {"tirads-acr-2017"}
    assert service.list_templates("tirads-acr-2017") == service.list_templates()
