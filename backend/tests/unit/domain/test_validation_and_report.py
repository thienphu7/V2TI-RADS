import pytest

from app.domain.common.extraction_result import SegmentInput
from app.domain.common.fields import merge
from app.domain.tirads.dictation.extraction import extract
from app.domain.tirads.fields import TIRADS_REGISTRY
from app.domain.tirads.findings import assess_nodule, features_of
from app.domain.tirads.render import ReportContext, render_report
from app.domain.tirads.scoring import NoduleFeatures
from app.domain.tirads.validation import check_nodule
from app.schemas.assessment import Severity, SpanStatus
from app.schemas.findings import FieldStatus, Override
from app.schemas.reports import Order
from app.services.reports import load_builtin_templates
from app.services.seed import PATIENTS

TEMPLATES = load_builtin_templates()


def build(lines: list[str], rules, overrides=None, confirmed=(), computed_volumes=False):
    ex = extract([SegmentInput(f"s{i}", t) for i, t in enumerate(lines)])
    fields, ids = merge(ex, overrides or {}, TIRADS_REGISTRY)
    assessments = {nid: assess_nodule(fields, nid, rules) for nid in ids}
    doc = render_report(
        ReportContext(
            template=TEMPLATES["nodule"],
            patient=PATIENTS[0],
            order=Order(ordered_at="2026-11-04T08:00:00"),
            fields=fields,
            nodule_ids=ids,
            assessments=assessments,
            confirmed_defaults=confirmed,
            computed_volumes=computed_volumes,
        )
    )
    return fields, ids, assessments, doc


def section_text(doc, key: str) -> str:
    sec = next(s for s in doc.sections if s.key == key)
    return "\n".join(line.text for line in sec.lines)


def test_stated_tr_differing_from_complete_score_is_an_error(rules) -> None:
    fields, ids, a, _ = build(
        [
            "thùy phải có nhân đặc giảm âm bờ đều trục song song không vôi hóa "
            "kích thước 12 nhân 10 nhân 9 tirads 3"
        ],
        rules,
    )
    issues = check_nodule(ids[0], 1, fields, a[ids[0]])
    mismatch = [i for i in issues if i.code == "TR_MISMATCH"]
    assert mismatch and mismatch[0].severity is Severity.ERROR


_COMPLETE_TR4 = (
    "thùy phải có nhân đặc giảm âm bờ đều trục song song không vôi hóa kích thước 12 nhân 10 nhân 9"
)


def _physician_reads(level: str) -> dict[str, Override]:
    return {"nodules.1.physician_tirads": Override(value=level, at="2026-11-04T08:00:00")}


def test_confirmed_physician_level_is_reported(rules) -> None:
    fields, ids, a, doc = build([_COMPLETE_TR4], rules, _physician_reads("TR5"))
    n = a[ids[0]]
    assert (n.tr_level, n.level_source, n.computed_level) == ("TR5", "physician", "TR4")
    assert n.points.total == 4  # points are untouched
    assert "ACR-TIRADS 5" in section_text(doc, "description")
    # the recommendation follows the reported level: 12 mm is past the TR5 FNA threshold
    assert n.recommendation.action.value == "fna"
    issues = check_nodule(ids[0], 1, fields, n)
    assert not any(i.severity is Severity.ERROR for i in issues if "TR_" in i.code)
    note = next(i for i in issues if i.code == "TR_PHYSICIAN_LEVEL")
    assert note.severity is Severity.WARNING and "TR4, 4 điểm" in note.message


def test_confirmed_physician_level_completes_a_provisional_score(rules) -> None:
    _, ids, a, _ = build(["thùy phải có nhân giảm âm bờ không đều"], rules, _physician_reads("TR4"))
    n = a[ids[0]]
    assert n.tr_status.value == "complete" and n.tr_level == "TR4" and n.level_source == "physician"


def test_physician_level_equal_to_points_keeps_the_points_source(rules) -> None:
    _, ids, a, _ = build([_COMPLETE_TR4], rules, _physician_reads("TR4"))
    assert a[ids[0]].level_source == "points" and a[ids[0]].tr_level == "TR4"


def test_dictated_level_alone_does_not_replace_the_points(rules) -> None:
    _, ids, a, _ = build([_COMPLETE_TR4 + " tirads 5"], rules)
    assert a[ids[0]].tr_level == "TR4" and a[ids[0]].level_source == "points"


def test_stated_tr_with_missing_features_is_only_a_warning(rules) -> None:
    fields, ids, a, _ = build(["thùy phải có nhân giảm âm bờ không đều tirads 5"], rules)
    codes = {i.code: i.severity for i in check_nodule(ids[0], 1, fields, a[ids[0]])}
    assert codes["TR_MISMATCH_PROVISIONAL"] is Severity.WARNING
    assert codes["SIZE_MISSING"] is Severity.WARNING


def test_none_combined_with_calcification_is_an_error(rules) -> None:
    fields, ids, a, _ = build(["có nhân đặc không vôi hóa", "có vôi hóa thô"], rules)
    assert any(
        i.code == "FOCI_NONE_COMBINED" and i.severity is Severity.ERROR
        for i in check_nodule(ids[0], 1, fields, a[ids[0]])
    )


def test_physician_override_survives_new_dictation(rules) -> None:
    override = {"nodules.1.echogenicity": Override(value="hypoechoic", at="2026-11-04T08:00:00")}
    fields, *_ = build(["thùy trái có nhân đặc đồng âm", "nhân đồng âm"], rules, override)
    st = fields["nodules.1.echogenicity"]
    assert st.value == "hypoechoic"
    assert st.status is FieldStatus.CONFIRMED
    assert st.overridden and st.suggestion == "isoechoic"


def test_unmentioned_normal_findings_render_as_unconfirmed_defaults(rules) -> None:
    _, _, _, doc = build(["thùy phải kích thước 15 nhân 12 nhân 45"], rules)
    spans = [s for sec in doc.sections for line in sec.lines for s in line.spans]
    lymph = [s for s in spans if s.default_key == "lymph.right"]
    assert lymph and lymph[0].status is SpanStatus.DEFAULT
    assert "lymph.right" in doc.defaults_in_use


def test_confirmed_defaults_are_no_longer_pending(rules) -> None:
    _, _, _, doc = build(
        ["thùy phải kích thước 15 nhân 12 nhân 45"], rules, confirmed=("lymph.right",)
    )
    assert "lymph.right" not in doc.defaults_in_use


def test_report_follows_reference_wording(rules) -> None:
    _, _, _, doc = build(
        [
            "thùy trái 1 phần 3 giữa có nhân đặc tăng âm",
            "bờ đều giới hạn rõ",
            "trục song song",
            "bên trong có vôi hóa thô",
            "KT 11 chấm 3 nhân 10 chấm 3 nhân 9 chấm 2 tirads 4",
        ],
        rules,
    )
    desc = section_text(doc, "description")
    assert (
        "Nhu mô 1/3 giữa có nhân đặc tăng âm, bờ đều, giới hạn rõ, trục lớn song song với bề mặt "
        "da, bên trong có vôi hóa thô, kích thước ~ 11.3 x 10.3 x 9.2 mm (ACR-TIRADS 4)."
    ) in desc
    concl = section_text(doc, "conclusion")
    assert "Hình ảnh nhân tăng âm thùy trái tuyến giáp (ACR-TIRADS 4)." in concl
    assert "Khuyến nghị: Kiểm tra định kỳ nốt thùy trái (TR4, 11.3 mm)" in concl


def test_incomplete_nodule_does_not_print_a_level(rules) -> None:
    _, _, _, doc = build(["thùy phải có nhân giảm âm"], rules)
    assert "(ACR-TIRADS: chưa đủ dữ liệu)" in section_text(doc, "conclusion")


def test_volume_is_never_computed(rules) -> None:
    fields, _, _, doc = build(["thùy phải kích thước 11 nhân 11 nhân 58"], rules)
    assert "11 x 11 x 58 mm." in section_text(doc, "description")
    assert " ml" not in section_text(doc, "description")
    assert fields["gland.right_lobe_volume"].status is FieldStatus.MISSING


def test_dictated_volumes_are_read_and_printed(rules) -> None:
    fields, ids, _, doc = build(
        [
            "thùy phải kích thước 21 nhân 10 nhân 43 4.7",
            "thùy trái kích thước 15 nhân 14 nhân 45 thể tích 4 phẩy 9 ml",
            "thùy trái 1 phần 3 giữa có nhân đặc tăng âm kích thước 12 nhân 11 nhân 9 thể tích 0.6",
        ],
        rules,
    )
    assert fields["gland.right_lobe"].value == {"length_mm": 21, "width_mm": 10, "ap_mm": 43}
    assert fields["gland.right_lobe_volume"].value == 4.7
    assert fields["gland.left_lobe_volume"].value == 4.9
    assert fields[f"nodules.{ids[0]}.volume"].value == 0.6
    desc = section_text(doc, "description")
    assert "21 x 10 x 43 mm ~ 4.7 ml" in desc
    assert "15 x 14 x 45 mm ~ 4.9 ml" in desc
    assert "12 x 11 x 9 mm ~ 0.6 ml" in desc


def test_a_whole_fourth_number_is_not_a_volume(rules) -> None:
    fields, ids, _, _ = build(["có nhân đặc kích thước 12 nhân 11 nhân 9 nhân 4"], rules)
    assert fields[f"nodules.{ids[0]}.volume"].value is None


def test_reports_signed_before_keep_the_computed_volume(rules) -> None:
    _, _, _, doc = build(["thùy phải kích thước 11 nhân 11 nhân 58"], rules, computed_volumes=True)
    assert "11 x 11 x 58 mm ~ 3.7 ml" in section_text(doc, "description")


def test_features_helper_reads_effective_values(rules) -> None:
    fields, ids, *_ = build(["có nhân đặc giảm âm kích thước 9"], rules)
    f = features_of(fields, ids[0])
    assert f == NoduleFeatures(composition="solid", echogenicity="hypoechoic", dimensions_mm=(9.0,))


def _lymph(side: str, status: str, description: str) -> dict[str, Override]:
    return {
        f"lymph.{side}.status": Override(value=status, at="2026-12-26T08:00:00Z"),
        f"lymph.{side}.description": Override(value=description, at="2026-12-26T08:00:00Z"),
    }


@pytest.mark.parametrize(
    ("status", "label"),
    [
        ("reactive", "Nghĩ tới hạch viêm phản ứng."),
        ("indeterminate", "Cần phân biệt hạch viêm / hạch bệnh lý."),
        ("suspicious", "Nghi hạch bệnh lý."),
    ],
)
def test_described_lymph_node_keeps_its_impression(rules, status: str, label: str) -> None:
    _, _, _, doc = build([], rules, _lymph("right", status, "nhóm IV, 1 hạch, 8 x 4 mm"))
    line = f"Hạch cổ phải: Nhóm IV, 1 hạch, 8 x 4 mm. {label}"
    assert line in section_text(doc, "description")
    assert line in section_text(doc, "conclusion")


def test_lymph_impression_is_not_repeated_when_the_description_states_it(rules) -> None:
    _, _, _, doc = build([], rules, _lymph("left", "suspicious", "nhóm III, nghi hạch di căn"))
    for key in ("description", "conclusion"):
        text = section_text(doc, key)
        assert "Hạch cổ trái: Nhóm III, nghi hạch di căn." in text
        assert "Nghi hạch bệnh lý" not in text


@pytest.mark.parametrize("separator", [" / ", "/"])
def test_the_printed_indeterminate_impression_is_not_repeated(rules, separator: str) -> None:
    phrase = f"Cần phân biệt hạch viêm{separator}hạch bệnh lý."
    _, _, _, doc = build([], rules, _lymph("left", "indeterminate", f"Nhóm IV. {phrase}"))
    for section in ("description", "conclusion"):
        text = section_text(doc, section)
        assert phrase in text
        assert text.count("Cần phân biệt hạch viêm") == 1


@pytest.mark.parametrize(
    "description",
    [
        "nhóm III, không thấy dấu hiệu hạch di căn",
        "nhóm III, phân biệt hạch viêm với hạch di căn",
    ],
)
def test_lymph_impression_is_printed_when_the_description_says_otherwise(
    rules, description: str
) -> None:
    _, _, _, doc = build([], rules, _lymph("left", "suspicious", description))
    assert "Nghi hạch bệnh lý." in section_text(doc, "description")
    assert "Nghi hạch bệnh lý." in section_text(doc, "conclusion")
