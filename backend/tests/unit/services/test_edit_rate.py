from app.manage import main
from app.schemas.reports import OverrideWrite, ReportCreate, SegmentSource
from app.services.edit_rate import case_edits, edit_rates
from app.services.reports import ReportService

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
