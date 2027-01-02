"""The report of a form pack: what must hold for every pack, and how one is composed."""

from collections.abc import Iterator
from typing import Any

import pytest

from app.domain.common.fields import spec_for
from app.domain.common.pack_report import (
    EXAM_CATEGORY,
    PackReportContext,
    default_labels,
    render_pack_report,
)
from app.domain.common.registry import registry_from_pack
from app.forms import pack_ontology
from app.forms.fields import FieldKind
from app.forms.report import pack_report
from app.schemas.assessment import ReportDocument, ReportSpan, SpanStatus
from app.schemas.findings import FieldState, FieldStatus
from app.schemas.rads_result import ExamResult, LesionResult
from app.schemas.reports import Order
from app.schemas.templates import ReportTemplate
from app.services.rads.pirads import PiRadsSystem
from tests.unit.forms.test_pack_report_block import FORMS

PI = "pirads-2-1"
# what the exam's own result decides, tested below
RESULTS = {"impression.category", "nodule.physician_category", "exam.clinical_diagnosis"}


def template(form: str, **change: Any) -> ReportTemplate:
    """Every section of the pack, with the lesions in the middle."""
    layout = pack_report(pack_ontology("data/forms", form)[0])
    sections = [{"type": "section", "id": k, "title": s.title} for k, s in layout.sections.items()]
    lesions = {"type": "lesions", "title": layout.lesion_name}
    body = {
        "id": "t", "name": "t", "kind": "custom", "form_id": form, "technique": "Kỹ thuật.",
        "blocks": [*sections[:2], lesions, *sections[2:]], **change,
    }  # fmt: skip
    return ReportTemplate.model_validate(body)


def context(
    form: str = PI,
    values: dict[str, Any] | None = None,
    *,
    exam: ExamResult | None = None,
    lesions: dict[int, LesionResult] | None = None,
    use: ReportTemplate | None = None,
    status: FieldStatus = FieldStatus.CONFIRMED,
    **more: Any,
) -> PackReportContext:
    """A case with these values; ids of lesions are read from their paths."""
    onto, _ = pack_ontology("data/forms", form)
    fields = {p: FieldState(path=p, value=v, status=status) for p, v in (values or {}).items()}
    ids = {int(p.split(".")[1]) for p in fields if p.startswith("nodules.")}
    return PackReportContext(
        name="PI-RADS",
        onto=onto,
        layout=pack_report(onto),
        template=use or template(form),
        order=Order(ordered_at="2027-01-02", clinical_diagnosis="PSA tăng"),
        fields=fields,
        nodule_ids=sorted(ids),
        lesions=lesions or {},
        exam=exam or ExamResult(rules_version="x"),
        **more,
    )


def render(*case: Any, **more: Any) -> tuple[ReportDocument, list[str]]:
    """The report of a case, and the values it does not say."""
    return render_pack_report(context(*case, **more))


def spans(doc: ReportDocument) -> list[ReportSpan]:
    return [s for sec in doc.sections for line in sec.lines for s in line.spans]


def text(doc: ReportDocument, key: str = "") -> str:
    return "\n".join(x.text for s in doc.sections if key in ("", s.key) for x in s.lines)


def each_value(form: str) -> Iterator[tuple[str, Any, bool]]:
    """(path, value, whether it says "nothing abnormal") of every value of every field."""
    onto, _ = pack_ontology("data/forms", form)
    samples = {FieldKind.TEXT: "lời bác sĩ", FieldKind.NUMBER: 7.5}
    for key, spec in onto.fields.items():
        path = key.replace("nodule.", "nodules.1.")
        if key in RESULTS:
            continue
        if spec.kind is FieldKind.DIMS:
            yield path, dict.fromkeys(spec.axes or ("long_mm", "short_mm"), 12), False
        elif spec.kind is FieldKind.FLAG:
            yield from ((path, True, False), (path, False, False))
        elif spec.kind in samples:
            yield path, samples[spec.kind], False
        else:
            for value, v in onto.values_of(key).items():
                yield path, [value] if spec.kind is FieldKind.MULTI else value, v.benign


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("form", FORMS)
def test_every_value_is_printed_or_named_as_not_printed(form: str, enabled: bool) -> None:
    base = template(form)
    use = base.model_copy(
        update={"blocks": [b.model_copy(update={"enabled": enabled}) for b in base.blocks]}
    )
    for path, value, benign in each_value(form):
        doc, lost = render(form, {path: value}, use=use)
        printed = any(s.field == path and s.status is SpanStatus.CONFIRMED for s in spans(doc))
        assert printed != (path in lost), (path, value)
        # only "nothing abnormal" may stay out, and only when its section is switched off
        assert printed or (benign and not enabled), (path, value)


@pytest.mark.parametrize("form", FORMS)
def test_an_abnormal_value_never_comes_with_the_normal_sentence(form: str) -> None:
    layout = pack_report(pack_ontology("data/forms", form)[0])
    registry = registry_from_pack(pack_ontology("data/forms", form)[0], form)
    for path, value, benign in each_value(form):
        assert spec_for(path, registry) is not None
        home = next((k for k, s in layout.sections.items() if path in s.fields), None)
        if home is None or benign:
            continue
        normal = layout.sections[home].normal
        doc, _ = render(form, {path: value})
        assert f"section.{home}" not in doc.defaults_in_use, (path, value)
        assert normal is None or normal.rstrip(".") not in text(doc), (path, value)


@pytest.mark.parametrize("form", FORMS)
def test_a_template_that_lacks_blocks_loses_no_finding(form: str) -> None:
    empty = template(form, blocks=[])
    for path, value, benign in each_value(form):
        assert benign or render(form, {path: value}, use=empty)[1] == [], (path, value)


def test_a_silent_exam_prints_marked_defaults_and_asks_for_the_rest() -> None:
    doc, _ = render()
    assert "- Túi tinh: Hai túi tinh không thấy bất thường." in text(doc)
    assert "section.seminal_vesicles" in doc.defaults_in_use
    assert "[tuyến tiền liệt?]" in text(doc)  # a section without a normal sentence
    assert text(doc, "conclusion") == "[tổn thương?]\nPhân loại: [PI-RADS?]"
    kept, _ = render(confirmed_defaults=["section.seminal_vesicles"])
    assert "section.seminal_vesicles" not in kept.defaults_in_use
    assert default_labels(template(PI))["section.seminal_vesicles"] == "túi tinh bình thường"


def test_a_normal_value_prints_the_sentence_of_the_template() -> None:
    own = template(PI)
    blocks = [
        b.model_copy(update={"default_phrase": "Túi tinh hai bên cân đối"})
        if b.id == "seminal_vesicles"
        else b
        for b in own.blocks
    ]
    use = own.model_copy(update={"blocks": blocks})
    normal, _ = render(values={"seminal_vesicles.status": "normal"}, use=use)
    assert "- Túi tinh: Túi tinh hai bên cân đối." in text(normal)
    assert "section.seminal_vesicles" not in normal.defaults_in_use
    invaded, _ = render(values={"seminal_vesicles.status": "invaded"}, use=use)
    assert "cân đối" not in text(invaded) and "Xâm lấn túi tinh." in text(invaded)


def test_other_needs_a_description() -> None:
    bare, _ = render(values={"bones.status": "other"})
    assert "- Xương: Xương vùng chậu: bất thường khác. [mô tả?]" in text(bare)
    told, lost = render(values={"bones.status": "other", "bones.description": "đặc xương cùng"})
    assert "- Xương: Đặc xương cùng." in text(told) and lost == []


def test_not_determinable_is_never_printed_as_normal() -> None:
    doc, _ = render(values={"bones.status": None}, status=FieldStatus.UNKNOWN)
    assert "- Xương: Xương vùng chậu: chưa xác định." in text(doc)
    assert "section.bones" not in doc.defaults_in_use


LESION = {
    "zone": "peripheral", "side": "right", "size": {"long_mm": 12, "short_mm": 9}, "t2w": "4",
    "dwi": "4", "dce": "positive", "epe": "none",
}  # fmt: skip


def lesion(nid: int, **change: Any) -> dict[str, Any]:
    return {f"nodules.{nid}.{k}": v for k, v in {**LESION, **change}.items()}


def test_a_lesion_is_described_line_by_line() -> None:
    doc, _ = render(values=lesion(1))
    assert (
        "- Tổn thương 1: Vùng ngoại vi, bên phải, kích thước 12 x 9 mm.\n"
        "o T2W 4/5.\no DWI 4/5.\no DCE dương tính.\no Chưa thấy xâm lấn ngoài vỏ bao."
    ) in text(doc)


def test_the_conclusion_lists_lesions_from_the_highest_and_keeps_their_numbers() -> None:
    results = {1: LesionResult(category="2", complete=True), 2: LesionResult(missing=["x"])}
    results[3] = LesionResult(category="4", complete=True)
    exam = ExamResult(category="4", category_source="computed", management="M.", rules_version="x")
    values = {**lesion(1), **lesion(2, side="left"), **lesion(3)}
    doc, _ = render(values=values, lesions=results, exam=exam)
    assert text(doc, "conclusion").splitlines() == [
        "Tổn thương 3, vùng ngoại vi, bên phải: PI-RADS 4.",
        "Tổn thương 1, vùng ngoại vi, bên phải: PI-RADS 2.",
        "Tổn thương 2, vùng ngoại vi, bên trái: [PI-RADS?].",
        "Phân loại: PI-RADS 4 - khả năng cao có ung thư tiền liệt tuyến có ý nghĩa lâm sàng.",
        "Khuyến nghị: M.",
    ]


def test_a_category_is_confirmed_only_by_the_physician() -> None:
    def status(said: FieldStatus, computed: str | None) -> tuple[str, SpanStatus]:
        result = {1: LesionResult(category=computed, complete=computed is not None)}
        values = {"nodules.1.physician_category": "5"}
        doc, _ = render(values=values, lesions=result, status=said)
        found = next(s for s in spans(doc) if s.field == "nodules.1.physician_category")
        return found.text, found.status

    assert status(FieldStatus.CONFIRMED, "4") == ("PI-RADS 5.", SpanStatus.CONFIRMED)
    assert status(FieldStatus.SUGGESTED, "4") == ("PI-RADS 4.", SpanStatus.SUGGESTED)
    assert status(FieldStatus.SUGGESTED, None) == ("PI-RADS 5.", SpanStatus.SUGGESTED)


def test_the_normal_conclusion_needs_the_statement_no_lesion_and_a_complete_exam() -> None:
    normal = "Không thấy tổn thương nghi ngờ ung thư tiền liệt tuyến có ý nghĩa lâm sàng."
    said = {"prostate.suspicious_lesion": "none"}
    done = ExamResult(category="1", complete=True, rules_version="x")
    assert normal in text(render(values=said, exam=done)[0])
    assert normal not in text(render(exam=done)[0])
    assert normal not in text(render(values=said)[0])
    assert normal not in text(render(values={**said, **lesion(1)}, exam=done)[0])
    other = done.model_copy(update={"applicable": False})
    doc, _ = render(values=said, exam=other)
    assert normal not in text(doc) and "Không áp dụng PI-RADS cho trường hợp này." in text(doc)


def test_abnormal_organs_are_repeated_in_the_conclusion() -> None:
    doc, _ = render(values={"lymph.status": "suspicious", "lymph.description": "hạch chậu 12 mm"})
    line = "Hạch chậu: Có hạch chậu nghi ngờ. Hạch chậu 12 mm."
    assert line in text(doc, "description") and line in text(doc, "conclusion")
    assert "Hạch chậu" not in text(render(values={"lymph.status": "none"})[0], "conclusion")


def test_computed_measures_stand_in_for_empty_fields_as_suggestions() -> None:
    exam = ExamResult(measures={"prostate.volume_ml": 31.2}, rules_version="x")
    doc, _ = render(exam=exam)
    found = next(s for s in spans(doc) if s.field == "prostate.volume_ml")
    assert found.status is SpanStatus.SUGGESTED and "31.2" in found.text
    said, _ = render(values={"prostate.volume_ml": 40}, exam=exam)
    assert "31.2" not in text(said)


def test_a_hand_edited_section_is_printed_as_edited_and_uses_no_default() -> None:
    doc, _ = render(section_edits={"description": "Bác sĩ viết."})
    assert text(doc, "description") == "Bác sĩ viết." and doc.defaults_in_use == []


def test_history_and_technique_have_their_place() -> None:
    doc, _ = render(values={"exam.psa_ng_ml": 6.5, "exam.protocol": "bpmri"})
    assert "- Thông tin lâm sàng: PSA (ng/mL): 6.5." in text(doc, "description")
    assert text(doc, "technique").startswith("Kỹ thuật.\nCộng hưởng từ hai tham số")
    assert text(doc, "diagnosis") == "PSA tăng"


def test_described_lesions_say_that_there_are_some_but_not_that_there_are_none() -> None:
    said = "prostate.suspicious_lesion"
    assert render(values={said: "present", **lesion(1)})[1] == []
    assert render(values={said: "none", **lesion(1)})[1] == [said]


def test_a_dictated_category_prints_as_a_suggestion_when_nothing_is_computed() -> None:
    said = {EXAM_CATEGORY: "4"}
    doc, lost = render(values=said, status=FieldStatus.SUGGESTED)
    found = next(s for s in spans(doc) if s.field == EXAM_CATEGORY)
    assert found.text.startswith("PI-RADS 4 - ") and found.status is SpanStatus.SUGGESTED
    assert lost == []
    unsure, _ = render(values={EXAM_CATEGORY: None}, status=FieldStatus.UNKNOWN)
    assert "Phân loại: [PI-RADS?]" in text(unsure)


def test_a_form_without_a_category_per_lesion_says_nothing_of_it() -> None:
    values = {"nodules.1.side": "right", "nodules.1.type": "mass"}
    doc, _ = render("birads-us-2025", values, lesions={1: LesionResult(complete=True)})
    assert "Tổn thương 1, khối, vú phải.\n" in text(doc, "conclusion")


def place_of(form: str, key: str) -> dict[str, Any]:
    """Values of lesion 1 that put it in a section."""
    section = pack_report(pack_ontology("data/forms", form)[0]).sections[key]
    return {
        f"nodules.1.{where.removeprefix('nodule.')}": values[0]
        for where, values in section.lesions.items()
    }


PLACES = [
    (form, key)
    for form in FORMS
    for key, section in pack_report(pack_ontology("data/forms", form)[0]).sections.items()
    if section.lesions
]


def test_every_paired_organ_says_which_lesions_lie_in_it() -> None:
    assert {form for form, _ in PLACES} == {
        "birads-mg-2025", "birads-us-2025", "orads-us-2022", PI,
    }  # fmt: skip


@pytest.mark.parametrize(("form", "key"), PLACES)
def test_a_lesion_takes_away_the_normal_sentence_of_its_place(form: str, key: str) -> None:
    layout = pack_report(pack_ontology("data/forms", form)[0])
    section = layout.sections[key]
    base = template(form)
    own = "Câu riêng của bác sĩ"
    blocks = [
        b.model_copy(update={"default_phrase": own}) if b.id == key else b for b in base.blocks
    ]
    for use, normal in (
        (base, str(section.normal)),
        (base.model_copy(update={"blocks": blocks}), own),
    ):
        assert normal.rstrip(".") in text(render(form, use=use)[0])
        doc, _ = render(form, place_of(form, key), use=use)
        assert normal.rstrip(".") not in text(doc)
        assert f"- {section.title}: Xem tổn thương 1." in text(doc)
        assert f"section.{key}" not in doc.defaults_in_use
        # not said where: neither side can be called normal
        doc, _ = render(form, {"nodules.1.size": {"length_mm": 9, "long_mm": 9}}, use=use)
        assert normal.rstrip(".") not in text(doc)


@pytest.mark.parametrize(
    ("values", "sections"),
    [
        ({"origin": "uncertain", "side": "right"}, ["ovary_right"]),
        ({"origin": "ovarian", "side": "midline"}, ["ovary_right", "ovary_left"]),
        ({"origin": "ovarian"}, ["ovary_right", "ovary_left"]),
    ],
)
def test_a_lesion_that_may_lie_there_takes_the_normal_sentence_too(
    values: dict[str, str], sections: list[str]
) -> None:
    doc, _ = render("orads-us-2022", {f"nodules.1.{k}": v for k, v in values.items()})
    ovaries = {"section.ovary_right", "section.ovary_left"}
    assert ovaries & set(doc.defaults_in_use) == ovaries - {f"section.{s}" for s in sections}
    assert text(doc).count("Xem tổn thương 1.") == len(sections)


@pytest.mark.parametrize("form", ["birads-us-2025", "birads-mg-2025"])
@pytest.mark.parametrize(("side", "other"), [("right", "left"), ("left", "right")])
def test_nothing_is_said_of_a_breast_that_was_not_examined(
    form: str, side: str, other: str
) -> None:
    title = {"left": "Vú trái", "right": "Vú phải"}[other]
    doc, _ = render(form, {"exam.side": side})
    assert f"section.breast_{side}" in doc.defaults_in_use
    assert f"- {title}:" not in text(doc) and "hai bên" not in text(doc)
    assert ("phải" if side == "right" else "trái") in text(doc, "technique")
    # what the physician says of it, or a lesion there, is never left out
    doc, lost = render(form, {"exam.side": side, f"breast_{other}.status": "absent"})
    assert f"- {title}: Đã cắt tuyến vú." in text(doc) and lost == []
    doc, _ = render(form, {"exam.side": side, "nodules.1.side": other})
    assert f"- {title}: Xem tổn thương 1." in text(doc)
    both, _ = render(form, {"exam.side": "both"})
    assert {"section.breast_left", "section.breast_right"} <= set(both.defaults_in_use)


def test_a_lesion_elsewhere_leaves_the_normal_sentence() -> None:
    doc, _ = render("birads-us-2025", {"nodules.1.side": "right"})
    assert "section.breast_left" in doc.defaults_in_use
    both, _ = render("birads-mg-2025", {"nodules.1.side": "bilateral"})
    assert not {"section.breast_left", "section.breast_right"} & set(both.defaults_in_use)
    outside = {"nodules.1.side": "right", "nodules.1.origin": "extraovarian"}
    assert "section.ovary_right" in render("orads-us-2022", outside)[0].defaults_in_use


def test_an_exam_without_contrast_is_not_said_to_have_contrast() -> None:
    (built_in,) = {t.technique for t in PiRadsSystem("data/forms", PI).templates.values()}
    use = template(PI, technique=built_in)
    default, _ = render(PI, use=use)
    assert text(default, "technique") == built_in and "sau tiêm thuốc" in built_in
    multi, _ = render(PI, {"exam.protocol": "mpmri"}, use=use)
    assert text(multi, "technique") == f"{built_in}\nCộng hưởng từ đa tham số."
    without, lost = render(PI, {"exam.protocol": "bpmri"}, use=use, status=FieldStatus.SUGGESTED)
    assert text(without, "technique") == (
        "Chụp cộng hưởng từ hai tham số, không tiêm thuốc đối quang từ."
    )
    assert lost == []
    spans = next(s for s in without.sections if s.key == "technique").lines[0].spans
    assert [s.status for s in spans if s.field == "exam.protocol"] == [SpanStatus.SUGGESTED]
    own, _ = render(PI, {"exam.protocol": "bpmri"}, use=template(PI, technique="Máy 3T."))
    assert text(own, "technique").startswith("Máy 3T.\nCộng hưởng từ hai tham số")


# (form, section, what was said elsewhere, the field that says the section is normal)
AGAINST = [
    ("lirads-ctmr-2018", "vessels", {"nodules.1.judgement": "tumor_in_vein"}, "vessels.status"),
    ("lirads-ctmr-2018", "liver", {"exam.risk": ["hbv", "cirrhosis"]}, "liver.morphology"),
    (PI, "neurovascular", {"nodules.1.epe": "definite"}, "neurovascular.status"),
    (PI, "neurovascular", {"nodules.1.epe": "indeterminate"}, "neurovascular.status"),
]


@pytest.mark.parametrize(("form", "key", "said", "status"), AGAINST)
def test_no_default_sentence_stands_against_what_was_said_elsewhere(
    form: str, key: str, said: dict[str, Any], status: str
) -> None:
    section = pack_report(pack_ontology("data/forms", form)[0]).sections[key]
    assert section.normal and section.normal in text(render(form)[0])
    doc, _ = render(form, said)
    assert section.normal not in text(doc) and f"section.{key}" not in doc.defaults_in_use
    assert f"- {section.title}: [" in text(doc)  # the physician is asked
    # a default confirmed before it was said does not come back
    doc, _ = render(form, said, confirmed_defaults={f"section.{key}"})
    assert section.normal not in text(doc)
    # the physician's own word for it is printed
    doc, _ = render(form, {**said, status: "normal"})
    assert section.normal in text(doc)


def test_a_default_the_department_wrote_is_held_back_too() -> None:
    use = template("lirads-ctmr-2018")
    blocks = [
        b.model_copy(update={"default_phrase": "Gan mềm mại."}) if b.id == "liver" else b
        for b in use.blocks
    ]
    use = use.model_copy(update={"blocks": blocks})
    assert "Gan mềm mại." in text(render("lirads-ctmr-2018", use=use)[0])
    doc, _ = render("lirads-ctmr-2018", {"exam.risk": ["cirrhosis"]}, use=use)
    assert "Gan mềm mại." not in text(doc)


def test_another_answer_of_the_same_field_leaves_the_default() -> None:
    other = {"exam.risk": ["hbv"], "nodules.1.judgement": "definitely_benign"}
    doc, _ = render("lirads-ctmr-2018", other)
    assert {"section.liver", "section.vessels"} <= set(doc.defaults_in_use)
    assert "section.neurovascular" in render(PI, {"nodules.1.epe": "abuts"})[0].defaults_in_use
