"""The report follows its findings: faults A1-A9 of the design of 2026-12-24, one test each.

``test_report_completeness`` sets every value of every field; the cases here fix the sentences.
"""

import pytest

from app.domain.lungrads.render import DASH
from app.schemas.findings import FieldStatus
from tests.unit.domain.lungrads.test_report_completeness import SYSTEM, Values, run

NODULE: Values = {
    "exam.comparison": "none",
    "nodules.1.attenuation": "solid",
    "nodules.1.lobe": "right_upper",
    "nodules.1.mean_diameter_mm": 5,
}


def codes(values: Values) -> set[str]:
    return {i.code for i in run(values)[1]}


def said(values: Values, template: str = "lungrads-nodule") -> list[str]:
    """Printed lines, with the en dash of the department form typed as "-"."""
    return run(values, template)[0].replace(DASH, "-").splitlines()


_NO_NODULE: Values = {"lungs.nodule_count": "none"}


# -- A1: the number of nodules -----------------------------------------------------------------


@pytest.mark.parametrize("count", ["single", "multiple_lt10", "multiple_gt10"])
def test_a1_nodules_said_but_not_described_give_no_category(count: str) -> None:
    values: Values = {"exam.comparison": "none", "lungs.nodule_count": count}
    lines = said(values)
    assert "Phân loại Lung-RADS: [phân loại Lung-RADS?]." in lines
    assert not any(line.startswith("Khuyến nghị") for line in lines)
    assert sum("[mô tả nốt?]" in line for line in lines) == 2  # description and conclusion
    assert "LUNGRADS_NODULES_NOT_DESCRIBED" in codes(values)


def test_a1_none_with_a_described_nodule_is_reminded() -> None:
    assert "LUNGRADS_NODULE_COUNT_MISMATCH" in codes({**NODULE, "lungs.nodule_count": "none"})
    assert "LUNGRADS_NODULE_COUNT_MISMATCH" in codes(
        {**NODULE, "lungs.nodule_count": "multiple_lt10"}
    )
    assert "LUNGRADS_NODULE_COUNT_MISMATCH" not in codes({**NODULE, "lungs.nodule_count": "single"})


def test_a1_a_cyst_or_an_airway_nodule_is_not_counted_as_a_nodule() -> None:
    values: Values = {
        "lungs.nodule_count": "none",
        "cyst.type": "thick_walled",
        "airway.nodule": "segmental_or_proximal",
    }
    assert "LUNGRADS_NODULE_COUNT_MISMATCH" not in codes(values)
    # "no nodule" must still be said
    del values["lungs.nodule_count"]
    assert "LUNGRADS_INCOMPLETE" in codes(values)


# -- A2, A9: a finding without a name or a description -----------------------------------------


@pytest.mark.parametrize(
    ("path", "value", "sentence"),
    [
        ("bones.status", "other", "Xương: bất thường khác [mô tả?]."),
        ("soft_tissue.status", "other", "Bất thường khác [mô tả?]."),
        ("pleura.findings", ["other"], "Màng phổi: bất thường khác [mô tả?]."),
        ("lungs.other_findings", ["other"], "Ghi nhận bất thường khác [mô tả?]."),
        ("heart.status", "abnormal", "Tim và màng ngoài tim: có bất thường [mô tả?]."),
        ("esophagus.status", "abnormal", "Thực quản: có bất thường [mô tả?]."),
        ("neck_base.status", "abnormal", "Vùng nền cổ: có bất thường [mô tả?]."),
        ("devices.status", "present", "Thiết bị y khoa: có thiết bị y khoa."),
    ],
)
def test_a2_a9_an_unnamed_finding_asks_for_its_description(
    path: str, value: str | list[str], sentence: str
) -> None:
    assert sentence in said({path: value})


@pytest.mark.parametrize(
    ("organ", "status", "sentence"),
    [
        ("heart", "abnormal", "Tim và màng ngoài tim: tràn dịch màng tim 8 mm."),
        ("bones", "other", "Xương: tràn dịch màng tim 8 mm."),
        ("adrenal", "mass", "Tuyến thượng thận hai bên: có khối. Tràn dịch màng tim 8 mm."),
        ("breast", "mass", "Tuyến vú hai bên: có khối. Tràn dịch màng tim 8 mm."),
    ],
)
def test_a9_the_description_replaces_the_question_and_keeps_a_named_finding(
    organ: str, status: str, sentence: str
) -> None:
    values: Values = {f"{organ}.status": status, f"{organ}.description": "tràn dịch màng tim 8 mm"}
    assert sentence in said(values)


def test_a_description_that_repeats_the_finding_is_printed_alone() -> None:
    values: Values = {
        "bones.status": "degenerative",
        "bones.description": "biến đổi thoái hóa cột sống ngực",
    }
    assert "Xương: biến đổi thoái hóa cột sống ngực." in said(values)


# -- A3: a block the template left off ---------------------------------------------------------


def test_a3_a_breast_mass_prints_in_the_nodule_template() -> None:
    assert "Tuyến vú hai bên: có khối." in said({"breast.status": "mass"})
    assert not any("Tuyến vú" in line for line in said({}))


# -- A4: category 0 ----------------------------------------------------------------------------


def test_a4_a_category_0_gives_its_reason() -> None:
    lines = said({"exam.comparison": "none", "lungs.fully_evaluable": "no", **_NO_NODULE})
    assert "Không đánh giá được toàn bộ phổi." in lines
    assert any(
        line.startswith(
            "Chưa hoàn chỉnh (không đánh giá được toàn bộ phổi) - phân loại Lung-RADS 0"
        )
        for line in lines
    )
    pending = said({"exam.comparison": "pending", **_NO_NODULE})
    assert any("(đang chờ phim chụp cũ để so sánh) - phân loại Lung-RADS 0" in x for x in pending)


def test_a4_a_category_0_set_by_the_physician_asks_for_the_reason_or_names_the_infection() -> None:
    zero: Values = {"exam.comparison": "none", "impression.category": "0", **_NO_NODULE}
    assert any(
        "(tổn thương nghĩ tới viêm nhiễm)" in line
        for line in said({**zero, "lungs.other_findings": ["infection"]})
    )
    assert any("Chưa hoàn chỉnh ([lý do?])" in line for line in said(zero))


# -- A5: the conclusion follows the lesions ----------------------------------------------------


def test_a5_a_cyst_and_an_airway_nodule_get_their_own_conclusion_line() -> None:
    lines = said(
        {
            **_NO_NODULE,
            "exam.comparison": "available",
            "exam.comparison_date": "2026-06-01",
            "cyst.type": "thick_walled",
            "cyst.lobe": "left_upper",
            "cyst.change": "growing_wall",
            "airway.nodule": "subsegmental",
            "airway.evolution": "stable",
        }
    )
    cyst = (
        "Nang thành dày thùy trên phổi trái - thành nang dày lên hoặc nốt thành tăng kích thước "
        "so với phim đối chiếu."
    )
    airway = "Nốt trong lòng phế quản dưới phân thùy - ổn định so với phim đối chiếu."
    assert lines.count(cyst) == 2 and lines.count(airway) == 2  # description and conclusion
    assert not any("Hiện không thấy khối" in line for line in lines)


# -- A6: other significant findings ------------------------------------------------------------


def test_a6_what_suggests_s_is_printed_instead_of_nothing_seen() -> None:
    line = "Các bất thường có ý nghĩa khác: "
    assert f"{line}giãn động mạch chủ lên ~ 45 mm; vôi hóa động mạch vành mức độ nặng." in said(
        {"aorta.ascending_diameter_mm": 45, "coronary.calcification": "severe"}
    )
    assert f"{line}[mô tả bất thường?]." in said({"incidental.significant": True})
    assert f"{line}nang gan." in said(
        {"incidental.significant": True, "incidental.description": "nang gan"}
    )


# -- A7: the vessels follow the measured diameters ---------------------------------------------


@pytest.mark.parametrize(
    ("aorta", "artery", "sentence"),
    [
        (41.9, 30.9, "Động mạch chủ và thân chung động mạch phổi không thấy giãn."),
        (42, 30.9, "Giãn động mạch chủ lên."),
        (50, 30.9, "Phình động mạch chủ lên."),
        (41.9, 31, "Giãn thân chung động mạch phổi."),
        (50, 31, "Phình động mạch chủ lên, giãn thân chung động mạch phổi."),
    ],
)
def test_a7_the_vessel_sentence_follows_the_diameters(
    aorta: float, artery: float, sentence: str
) -> None:
    values: Values = {
        "aorta.ascending_diameter_mm": aorta,
        "pulmonary_artery.diameter_mm": artery,
    }
    sentences = [x for x in said(values) if "giãn" in x.lower() or "phình" in x.lower()]
    assert sentences[0] == sentence


def test_a7_a_normal_status_against_a_wide_aorta_is_reminded() -> None:
    values: Values = {"aorta.ascending_diameter_mm": 45, "aorta.status": "normal"}
    assert "LUNGRADS_NOT_PRINTED" in codes(values)


# -- A8: what the engine uses is printed -------------------------------------------------------


def test_a8_features_component_growth_and_prior_category_are_printed() -> None:
    lines = said(
        {
            "exam.comparison": "available",
            "exam.comparison_date": "2026-06-01",
            "nodules.1.attenuation": "part_solid",
            "nodules.1.lobe": "lingula",
            "nodules.1.mean_diameter_mm": 9,
            "nodules.1.solid_component_mm": 5,
            "nodules.1.solid_component_evolution": "growing",
            "nodules.1.suspicious_features": ["pleural_invasion", "metastatic_disease"],
            "nodules.1.evolution": "stable",
            "nodules.1.prior_category": "3",
        }
    )
    assert (
        "Nốt bán đặc thùy lưỡi phổi trái, đường kính ~ 9 mm, phần đặc ~ 5 mm (tăng kích thước so "
        "với phim đối chiếu), nghi ngờ xâm lấn màng phổi, kèm tổn thương di căn rõ - ổn định so "
        "với phim đối chiếu - Lung-RADS lần trước: 3."
    ) in lines


# -- the net under all of them -----------------------------------------------------------------


def test_a_value_no_sentence_says_is_named_once_with_its_nodule() -> None:
    values: Values = {
        **NODULE,
        "nodules.1.size": {"long_mm": 7, "short_mm": None},  # the dictated mean is printed
        "pleura.status": "normal",
        "pleura.findings": ["effusion"],
    }
    (issue,) = [i for i in run(values)[1] if i.code == "LUNGRADS_NOT_PRINTED"]
    assert "Nốt 1: kích thước (trục dài x trục ngắn)" in issue.message
    assert "màng phổi (không bất thường)" in issue.message


def test_suggested_values_are_covered_like_confirmed_ones() -> None:
    _, issues, _ = run({"recommendation": ["other"]}, status=FieldStatus.SUGGESTED)
    assert any(i.code == "LUNGRADS_NOT_PRINTED" for i in issues)


def test_the_new_fields_are_on_the_screen() -> None:
    rows = {r["path"] for s in SYSTEM.field_definitions()["layout"]["sections"] for r in s["rows"]}
    assert {"heart.description", "devices.status", "cyst.description"} <= rows
