"""Reminders of a form pack's report: what blocks signing, what only reminds."""

from typing import Any

import pytest

from app.domain.common.constraints import constraint_issues
from app.domain.common.fields import is_valid_value
from app.domain.common.negation import DenialCheck, pack_normal
from app.domain.common.pack_checks import centimetres_kept, pack_issues
from app.domain.common.registry import registry_from_pack
from app.forms import pack_ontology
from app.forms.extraction import extraction_schema, system_prompt
from app.forms.fields import FieldKind
from app.messages.pack import PACK_MSG
from app.schemas.assessment import Issue, Severity
from app.schemas.findings import Evidence, FieldState, FieldStatus, Suggestion
from app.schemas.rads_result import ExamResult, LesionResult
from tests.unit.domain.test_pack_report import PI, context, lesion
from tests.unit.forms.test_pack_report_block import FORMS

ONTO, RAW = pack_ontology("data/forms", PI)
LIMITS = RAW["thresholds"]
NAMES = {1: "Tổn thương 1", 2: "Tổn thương 2"}
CATEGORY = "nodules.1.physician_category"


def issues(
    values: dict[str, Any], *, unprinted: Any = (), denied: Any = None, **more: Any
) -> list[Issue]:
    ctx = context(PI, values, **more)
    notices = {"SOME": "một lời nhắc."}
    return pack_issues(ctx, NAMES, LIMITS, notices, unprinted, denied or {})


def codes(found: list[Issue]) -> list[str]:
    return [i.code for i in found]


def said(
    path: str, value: Any, quote: str, status: FieldStatus = FieldStatus.SUGGESTED
) -> FieldState:
    evidence = Evidence(segment_id="s", quote=quote, phrase=quote, rule="slm", rule_label="AI")
    return FieldState(path=path, value=value, status=status, evidence=evidence)


def test_a_category_that_differs_blocks_signing_until_the_physician_confirms_it() -> None:
    four = {1: LesionResult(category="4", complete=True)}
    exam = ExamResult(computed_category="4", category="4", complete=True, rules_version="x")
    heard: dict[str, Any] = {"lesions": four, "exam": exam, "status": FieldStatus.SUGGESTED}
    found = issues({CATEGORY: "5"}, **heard)
    assert [(i.code, i.severity, i.field) for i in found] == [
        ("CATEGORY_MISMATCH", Severity.ERROR, CATEGORY)
    ]
    assert "Tổn thương 1: PI-RADS bác sĩ đọc (5) khác mức tính theo dữ liệu (4)" in found[0].message
    found = issues({"impression.category": "3"}, **heard)
    assert found[0].severity is Severity.ERROR and found[0].message.startswith("PI-RADS bác sĩ")
    confirmed = issues({CATEGORY: "5"}, lesions=four, exam=exam)
    assert [(i.code, i.severity) for i in confirmed] == [
        ("CATEGORY_BY_PHYSICIAN", Severity.WARNING)
    ]
    assert issues({CATEGORY: "4"}, **heard) == []


@pytest.mark.parametrize("path", [CATEGORY, "impression.category"])
def test_a_dictated_category_with_none_computed_waits_for_the_physician(path: str) -> None:
    one = {1: LesionResult()}
    (found,) = issues({path: "5"}, lesions=one, status=FieldStatus.SUGGESTED)
    assert (found.code, found.severity, found.field) == (
        "CATEGORY_NOT_CONFIRMED", Severity.ERROR, path,
    )  # fmt: skip
    assert "PI-RADS 5" in found.message
    assert issues({path: "5"}, lesions=one) == []


@pytest.mark.parametrize("status", [FieldStatus.SUGGESTED, FieldStatus.CONFIRMED])
def test_a_place_cannot_be_normal_with_a_lesion_in_it(status: FieldStatus) -> None:
    values = {"peripheral_zone.status": "normal", "nodules.1.zone": "peripheral"}
    (found,) = issues(values, status=status)
    assert (found.code, found.severity, found.field) == (
        "NORMAL_WITH_LESION", Severity.ERROR, "peripheral_zone.status",
    )  # fmt: skip
    assert found.message.startswith("Vùng ngoại vi: ghi là bình thường nhưng có tổn thương 1 ở đó")
    assert issues({**values, "nodules.1.zone": "transition"}, status=status) == []
    assert issues({**values, "peripheral_zone.status": "focal"}, status=status) == []


def test_what_is_missing_is_said_once_per_lesion_and_once_for_the_exam() -> None:
    missing = ["nodules.1.t2w", "nodules.1.dwi"]
    exam = ExamResult(missing=["exam.protocol", *missing], rules_version="x")
    found = issues(lesion(1), lesions={1: LesionResult(missing=missing)}, exam=exam)
    assert [i.message for i in found if i.code == "CATEGORY_INCOMPLETE"] == [
        "Chưa có kỹ thuật chụp; chưa xếp mức PI-RADS được.",
        "Tổn thương 1: chưa có điểm T2W, điểm DWI; chưa xếp mức PI-RADS được.",
    ]


def test_outside_the_standard_only_the_reason_is_said() -> None:
    exam = ExamResult(
        applicable=False, notices=["SOME"], missing=["exam.protocol"], rules_version="x"
    )
    found = issues(lesion(1), lesions={1: LesionResult(missing=["nodules.1.t2w"])}, exam=exam)
    assert [(i.code, i.message) for i in found] == [("SOME", "một lời nhắc.")]


def test_notices_of_a_lesion_name_it_and_readings_to_review_are_named() -> None:
    row = ONTO.assessment["awaiting_review"][0]
    exam = ExamResult(awaiting_review=[row["id"]], complete=True, rules_version="x")
    found = issues(lesion(1), lesions={1: LesionResult(complete=True, notices=["SOME"])}, exam=exam)
    assert [i.message for i in found if i.code == "SOME"] == ["Tổn thương 1: một lời nhắc."]
    assert row["label"] in next(i.message for i in found if i.code == "AWAITING_REVIEW")
    assert {i.severity for i in found} == {Severity.INFO}


def test_values_not_printed_are_one_reminder_without_those_named_already() -> None:
    paths = ["exam.comparison", "nodules.1.dce"]
    found = issues({"exam.protocol": "bpmri", "nodules.1.dce": "positive"}, unprinted=paths)
    assert codes(found) == ["BPMRI_WITH_DCE", "NOT_PRINTED"]
    assert found[1].message == "Có trong dữ liệu nhưng không in trong báo cáo: phim so sánh."


@pytest.mark.parametrize(
    ("size", "t2w", "epe", "code"),
    [
        (15, "4", "none", ["SCORE_4_LARGE"]),
        (14.9, "4", "none", []),
        (14.9, "5", "none", ["SCORE_5_SMALL"]),
        (15, "5", "none", []),
        (14.9, "5", "definite", []),
    ],
)
def test_constraints_read_a_size_against_the_limit_the_pack_names(
    size: float, t2w: str, epe: str, code: list[str]
) -> None:
    values = lesion(2, size={"short_mm": 3, "long_mm": size}, t2w=t2w, dwi="2", epe=epe)
    fields = {p: FieldState(path=p, value=v, status="confirmed") for p, v in values.items()}
    found = constraint_issues(ONTO, fields, {2: "Tổn thương 2"}, LIMITS)
    assert codes(found) == code
    assert all(i.field == "nodules.2.t2w" and i.severity is Severity.WARNING for i in found)
    assert constraint_issues(ONTO, {}, {2: "Tổn thương 2"}, LIMITS) == []


def test_a_constraint_may_require_every_field_it_names() -> None:
    rule = {"id": "R", "if": {"nodule.t2w": {"not": []}}, "message": "{nodule}"}
    rule["require"] = ["exam.comparison", "nodule.side"]
    onto = ONTO.model_copy(update={"constraints": (rule,)})
    values = {"nodules.1.t2w": "4", "exam.comparison": "MRI"}
    fields = {p: FieldState(path=p, value=v, status="confirmed") for p, v in values.items()}
    assert [i.field for i in constraint_issues(onto, fields, {1: "A"})] == ["nodules.1.side"]


@pytest.mark.parametrize(
    ("value", "quote", "kept"),
    [
        ({"long_mm": 3.2}, "kích thước 3.2 cm", True),
        ({"long_mm": 32}, "kích thước 3.2 cm", False),
        ({"long_mm": 3, "short_mm": 2}, "kích thước 3 x 2 cm", True),
        ({"long_mm": 30, "short_mm": 20}, "kích thước ba nhân hai xen ti mét", False),
        ({"long_mm": 3, "short_mm": 2}, "kích thước 3 x 2 mm", False),
        (1.2, "dày 1,2 cm", True),
        ("1.2", "dày 1,2 cm", False),
    ],
)
def test_a_size_left_in_centimetres_is_noticed(value: Any, quote: str, kept: bool) -> None:
    assert centimetres_kept(said("nodules.1.size", value, quote)) is kept
    mine = said("nodules.1.size", value, quote, FieldStatus.CONFIRMED)
    assert not centimetres_kept(mine)  # the physician has decided


@pytest.mark.parametrize("form", FORMS)
def test_no_value_is_denied_by_the_words_the_pack_says_it_with(form: str) -> None:
    onto, _ = pack_ontology("data/forms", form)
    check = DenialCheck(onto, pack_normal(onto))
    for key, spec in onto.fields.items():
        for value, v in onto.values_of(key).items():
            for phrase in v.say:
                read: Any = [value] if spec.kind is FieldKind.MULTI else value
                assert check.denied_part(key, read, phrase) is None, (key, value, phrase)


def test_an_abnormal_value_with_a_denial_in_its_quote_is_left_out_and_reminded() -> None:
    check = DenialCheck(ONTO, pack_normal(ONTO))
    path, quote = "lymph.status", "không thấy hạch chậu nghi ngờ"
    assert check.denied(path, "suspicious", quote)
    assert check.denied("exam.prior_treatment", True, "chưa điều trị ung thư")
    assert not {"nodule.side", "nodule.zone", "nodule.physician_category"} & set(check.normal)
    held = {path: Suggestion(value="suspicious", evidence=said(path, "x", quote).evidence)}
    found = issues({path: None}, denied=held, status=FieldStatus.MISSING)
    assert codes(found) == ["NEGATED_QUOTE"] and quote in found[0].message


@pytest.mark.parametrize("form", FORMS)
def test_every_size_has_the_axes_of_its_field(form: str) -> None:
    onto, _ = pack_ontology("data/forms", form)
    registry = registry_from_pack(onto, form)
    schema = extraction_schema(onto, form)["properties"]
    asked = system_prompt(onto, "{{exam_fields}}\n{{nodule_fields}}")
    for key, spec in onto.fields.items():
        if spec.kind is not FieldKind.DIMS:
            continue
        axes = spec.axes or ("long_mm", "short_mm")
        path = key.replace("nodule.", "nodules.1.")
        assert is_valid_value(path, dict.fromkeys(axes, 12), registry)
        assert not is_valid_value(path, {"other_mm": 12}, registry)
        holder = schema["fields"]
        if path != key:
            holder = schema["nodules"]["items"]["properties"]["fields"]
        name = key.removeprefix("nodule.")
        value = holder["properties"][name]["properties"]["value"]
        assert (tuple(value["properties"]), value["required"]) == (axes, [axes[0]])
        assert "{" + ", ".join(f'"{a}": số' for a in axes) + "}" in asked


def test_every_reminder_ends_its_sentence() -> None:
    assert all(text.endswith(".") for text in PACK_MSG.values())
