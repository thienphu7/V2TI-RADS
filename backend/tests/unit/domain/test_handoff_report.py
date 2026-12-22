"""Department form rules from the physician-reviewed handoff: inference N01, non-mass lesions,
grouped nodule sentences, conclusion order and the new findings choices."""

from app.domain.common.issues import nodule_label
from app.domain.tirads.validation import check_nodule
from app.schemas.assessment import RecommendationAction, TrStatus
from tests.unit.domain.test_validation_and_report import build, section_text


def codes(fields, nid, a) -> set[str]:
    return {i.code for i in check_nodule(nid, nodule_label(1), fields, a)}


def test_echogenicity_without_composition_is_inferred_solid(rules) -> None:
    fields, ids, a, doc = build(
        ["thùy phải 1/3 giữa có nhân giảm âm bờ đều trục song song không vôi hóa kích thước 6"],
        rules,
    )
    comp = fields[f"nodules.{ids[0]}.composition"]
    assert comp.value == "solid" and comp.evidence is not None and comp.evidence.rule == "N01"
    assert a[ids[0]].tr_level == "TR4"
    assert "COMPOSITION_INFERRED" in codes(fields, ids[0], a[ids[0]])
    assert "có nhân đặc giảm âm" in section_text(doc, "description")


def test_non_mass_lesion_is_described_but_not_scored(rules) -> None:
    fields, ids, a, doc = build(
        [
            "thùy trái 1/3 trên có dải giảm âm không tạo khối",
            "bờ không rõ giới hạn không rõ kích thước 2.9 nhân 2.8 nhân 3.8",
        ],
        rules,
    )
    assert fields[f"nodules.{ids[0]}.kind"].value == "hypoechoic_band"
    assert a[ids[0]].tr_status is TrStatus.NOT_SCORED
    assert (
        "Nhu mô 1/3 trên có dải giảm âm không tạo khối, bờ không rõ, giới hạn không rõ, "
        "kích thước ~ 2.9 x 2.8 x 3.8 mm"
    ) in section_text(doc, "description")
    concl = section_text(doc, "conclusion")
    assert "TIRADS" not in concl
    assert "Hiện chưa phát hiện bất thường" in concl


def test_non_mass_lesion_must_be_read_in_full(rules) -> None:
    fields, ids, a, _ = build(["thùy trái có vùng giảm âm không tạo khối"], rules)
    issues = check_nodule(ids[0], nodule_label(1, True), fields, a[ids[0]])
    incomplete = [i for i in issues if i.code == "NON_MASS_INCOMPLETE"]
    assert incomplete and "kích thước" in incomplete[0].message


def test_identical_nodules_form_one_sentence_and_one_conclusion_line(rules) -> None:
    lines = [
        "thùy phải kích thước 22 nhân 18 nhân 61",
        "nhu mô đồng nhất",
        "rải rác có nhân hỗn hợp chủ yếu là phần tổ chức đặc đồng âm bờ đều giới hạn rõ "
        "trục song song không vôi hóa kích thước 13.8 nhân 12.7 nhân 7.1",
        "rải rác có nhân hỗn hợp chủ yếu là phần tổ chức đặc đồng âm bờ đều giới hạn rõ "
        "trục song song không vôi hóa kích thước 7.4 nhân 4.4",
        "1/3 giữa có nhân đặc giảm âm bờ đều giới hạn rõ trục song song không vôi hóa "
        "kích thước 2 nhân 2 nhân 2.1",
        "thùy trái 1/3 dưới có nhân hỗn hợp chủ yếu là phần tổ chức đặc đồng âm bờ đều "
        "giới hạn rõ trục song song không vôi hóa kích thước 5 nhân 4.2",
    ]
    *_, doc = build(lines, rules)
    desc = section_text(doc, "description")
    assert (
        "Nhu mô có các nhân hỗn hợp, chủ yếu là phần tổ chức đặc đồng âm, bờ đều, giới hạn rõ, "
        "trục lớn song song với bề mặt da, bên trong không có vi vôi hóa, "
        "kích thước ~ 13.8 x 12.7 x 7.1 mm; ~ 7.4 x 4.4 mm (ACR-TIRADS 2)."
    ) in desc
    concl = section_text(doc, "conclusion").splitlines()
    assert concl[0] == "Hình ảnh nhân giảm âm thùy phải tuyến giáp (ACR-TIRADS 4)."
    assert concl[1] == "Hình ảnh nhân hỗn hợp hai thùy tuyến giáp (ACR-TIRADS 2)."


def test_undescribed_mixed_cystic_nodules_print_without_missing_markers(rules) -> None:
    fields, ids, a, doc = build(
        ["thùy trái rải rác có nhân hỗn hợp chủ yếu là phần nang kích thước 8.7 nhân 3.5"], rules
    )
    assert a[ids[0]].tr_level == "TR2"
    nodule_line = next(t for t in section_text(doc, "description").splitlines() if "nhân" in t)
    assert "?]" not in nodule_line
    assert "Hình ảnh nang hỗn hợp thùy trái tuyến giáp (ACR-TIRADS 2)." in section_text(
        doc, "conclusion"
    )
    assert "DEFAULTED_FEATURES" in codes(fields, ids[0], a[ids[0]])


def test_nodule_without_position_is_flagged(rules) -> None:
    fields, ids, a, _ = build(["thùy phải có nhân đặc giảm âm kích thước 6"], rules)
    assert "SEGMENT_MISSING" in codes(fields, ids[0], a[ids[0]])


def test_gland_choices_from_the_reviewed_form(rules) -> None:
    fields, _, _, doc = build(
        [
            "nhu mô giảm âm không đồng nhất",
            "tưới máu tăng mạnh",
            "eo tuyến dày 6 mm",
        ],
        rules,
    )
    assert fields["gland.echotexture"].value == "hypo_heterogeneous"
    assert fields["gland.vascularity"].value == "markedly_increased"
    assert "gland.isthmus_thickness" not in fields  # department: measurement only
    assert fields["gland.isthmus_thickness_mm"].value == 6
    desc = section_text(doc, "description")
    assert "Bề dày eo tuyến ~ 6 mm" in desc
    assert "tăng tưới máu mô tuyến mạnh" in desc
    assert "Hình ảnh nhu mô tuyến giáp giảm âm không đồng nhất." in section_text(doc, "conclusion")


def test_undictated_isthmus_has_no_default_sentence(rules) -> None:
    """Department convention: no "Bề dày eo tuyến bình thường" when the isthmus was not read."""
    *_, doc = build(["nhu mô đồng nhất"], rules)
    desc = section_text(doc, "description")
    assert "Bề dày eo" not in desc
    assert "o Nhu mô đồng nhất." in desc
    assert "isthmus" not in doc.defaults_in_use


def test_indeterminate_lymph_node_suggests_node_fna(rules) -> None:
    fields, _, _, doc = build(
        ["hạch cổ phải nhóm III cần phân biệt hạch viêm hay hạch bệnh lý kích thước 12 nhân 6"],
        rules,
    )
    assert fields["lymph.right.status"].value == "indeterminate"
    assert "Khuyến nghị: Nên phối hợp thêm FNA hạch cổ phải." in section_text(doc, "conclusion")


def test_small_tr5_still_needs_fna(rules) -> None:
    _, ids, a, doc = build(
        [
            "thùy phải 1/3 dưới có nhân đặc rất giảm âm bờ không đều trục vuông góc "
            "có vi vôi hóa kích thước 4.1 nhân 3 nhân 3.5"
        ],
        rules,
    )
    assert a[ids[0]].tr_level == "TR5"
    assert a[ids[0]].recommendation.action is RecommendationAction.FNA
    assert "nốt thùy phải (TR5, 4.1 mm)" in section_text(doc, "conclusion")
