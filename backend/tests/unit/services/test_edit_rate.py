import pytest

from app.manage import main
from app.schemas.reports import OverrideWrite, ReportCreate, SegmentSource, SlmRecord
from app.services.edit_rate import case_edits, edit_rates
from app.services.reports import ReportService
from tests.golden import make_lungrads_golden as lung

LINE = "thùy phải 1/3 giữa có nhân đặc giảm âm bờ đều kích thước 12 nhân 11 nhân 9"


def new_case(service: ReportService, *lines: str) -> str:
    rid = service.create(ReportCreate(patient_id="p-demo-01", template_id="nodule")).id
    for line in lines:
        service.add_segment(rid, line, SegmentSource.TYPED)
    return rid


def test_signing_the_draft_as_it_is_is_no_edit(service, store) -> None:
    rid = new_case(service, LINE)
    service.finalize(rid)
    c = case_edits(service, store.get_report(rid))
    assert (c.asr, c.slm, c.edits) == ("typed", "none", 0)
    assert c.slots == len(service.get(rid).fields) > 0


def test_a_changed_value_and_a_nodule_added_by_hand_are_edits(service, store) -> None:
    rid = new_case(service, LINE)
    assert service.get(rid).fields["nodules.1.composition"].value == "solid"
    service.set_override(rid, "nodules.1.composition", OverrideWrite(value="cystic"))
    service.add_nodule(rid)
    service.finalize(rid)
    assert case_edits(service, store.get_report(rid)).edits == 2


def test_only_finalized_cases_count_and_all_is_last(service, store) -> None:
    signed = new_case(service, LINE)
    service.set_override(signed, "nodules.1.composition", OverrideWrite(value="cystic"))
    service.finalize(signed)
    new_case(service, LINE)  # a draft: not counted
    rows = edit_rates(service, store.list_reports())
    assert [(r["asr"], r["slm"], r["cases"]) for r in rows] == [
        ("typed", "none", 1),
        ("all", "all", 1),
    ]
    assert rows[0]["edits"] == 1
    assert rows[0]["edit_rate"] == rows[0]["pooled"] == round(1 / rows[0]["slots"], 4)


def test_the_command_prints_counts_without_identifiers(service, store, monkeypatch, capsys) -> None:
    rid = new_case(service, LINE)
    service.finalize(rid)
    monkeypatch.setattr("app.manage.SqlStore.from_url", lambda url: store)
    monkeypatch.setattr(store, "close", lambda: None)
    main(["edit-rate"])
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "asr,slm,cases,edit_rate,pooled,edits,slots"
    assert rid not in out and "p-demo-01" not in out


@pytest.mark.parametrize("answered", [True, False])
def test_a_lung_case_counts_for_the_model_that_read_it(answered: bool) -> None:
    service, store = lung.new_service()
    try:
        case = next(c for c in lung.CASES if c.id == "solid-4mm")
        lung.case_snapshot(service, store, case)  # answered by GOLD_MODEL, then signed
        (report,) = store.list_reports()
        if not answered:
            slm = SlmRecord.model_validate({**report.state.slm.model_dump(), **NO_ANSWER})
            state = report.state.model_copy(update={"slm": slm})
            report = report.model_copy(update={"state": state})
        assert case_edits(service, report).slm == (lung.tirads.GOLD_MODEL if answered else "none")
    finally:
        store.close()


NO_ANSWER = {"extraction": None, "lungrads_extraction": None, "answer": None}


def test_the_command_names_the_model_of_a_lung_case(monkeypatch, capsys) -> None:
    service, store = lung.new_service()
    lung.case_snapshot(service, store, next(c for c in lung.CASES if c.id == "solid-4mm"))
    monkeypatch.setattr("app.manage.SqlStore.from_url", lambda url: store)
    main(["edit-rate"])  # with its own service, which is given no list of forms
    rows = capsys.readouterr().out.splitlines()
    assert rows[1].startswith(f"typed,{lung.tirads.GOLD_MODEL},1,")
