"""Lung-RADS report renderer: golden reports from the department's samples, and its rules.

The three golden cases re-enter the department's sample reports ("3 Mẫu LUNG-RADS") as field
values; the expected text is in tests/fixtures/lungrads/. To rewrite those files after a
deliberate wording change, run with V2T_UPDATE_GOLDEN=1 and review the diff
(docs/lungrads-report.md, "Golden reports").
"""

import os
from pathlib import Path

import pytest
import yaml

from app.domain.report.lungrads import (
    DASH,
    PHRASE_FIELDS,
    LungRadsSuggestion,
    LungReportContext,
    dims_list,
    document_text,
    mean_diameter_mm,
    render_lung_report,
    wording_from_pack,
)
from app.schemas.assessment import ReportDocument, SpanStatus
from app.schemas.findings import FieldState, FieldStatus, FieldValue
from app.schemas.reports import Order
from app.services.lungrads_templates import (
    LUNGRADS_ONTOLOGY,
    load_lung_templates,
    load_lung_wording,
)

GOLDEN = Path(__file__).resolve().parents[2] / "fixtures" / "lungrads"
UPDATE = os.environ.get("V2T_UPDATE_GOLDEN") == "1"
TEMPLATES = load_lung_templates()
WORDING = load_lung_wording()
ORDER = Order(
    ordered_at="2026-12-08T10:07:00",
    service="CT",
    order_name="Chụp cắt lớp vi tính phổi liều thấp tầm soát u",
)


def fields(
    values: dict[str, FieldValue], status: FieldStatus = FieldStatus.CONFIRMED
) -> dict[str, FieldState]:
    return {p: FieldState(path=p, value=v, status=status) for p, v in values.items()}


def render(
    values: dict[str, FieldValue],
    template: str = "lungrads-nodule",
    nodule_ids: tuple[int, ...] = (),
    diagnosis: str = "",
    **kw,
) -> ReportDocument:
    return render_lung_report(
        LungReportContext(
            template=TEMPLATES[template],
            order=ORDER.model_copy(update={"clinical_diagnosis": diagnosis}),
            fields=fields(values),
            nodule_ids=nodule_ids,
            wording=WORDING,
            **kw,
        )
    )


def text(doc: ReportDocument, section: str) -> str:
    sec = next(s for s in doc.sections if s.key == section)
    return "\n".join(line.text for line in sec.lines)


# -- golden reports ----------------------------------------------------------------------------

SAMPLE_1_KNOWN_CANCER = dict(
    diagnosis=("Ung thư vòm cT3N1M0 - Ung thư phổi trái cT2N0M0 đã điều trị xạ trị"),
    nodule_ids=(1,),
    values={
        "exam.known_lung_cancer": True,
        "exam.comparison": "available",
        "exam.comparison_date": "25/8/2026",
        "exam.dlp_mgy_cm": 97,
        "nodules.1.attenuation": "solid",
        "nodules.1.lobe": "left_upper",
        "nodules.1.size": {"length_mm": 29, "width_mm": 36},
        "nodules.1.margin": "irregular",
        "nodules.1.other_description": (
            "giới hạn khá rõ, xung quanh có xơ hóa gây co kéo nhẹ nhu mô lân cận, tiếp xúc rộng "
            "với màng phổi ngang mức, kèm theo có giãn nhẹ một số nhánh động mạch phổi lân cận "
            "tổn thương"
        ),
        "nodules.1.evolution": "growing",
        "lungs.other_description": "Dày kẽ dưới màng phổi thùy dưới hai phổi",
        "airway.nodule": "none",
        "pleura.description": (
            "Ít dịch mỏng khoang màng phổi trái dày ~ 3 mm. Không thấy tràn dịch - tràn khí "
            "khoang màng phổi phải"
        ),
        "lymph.description": (
            "Không thấy hạch to bất thường trung thất. Rốn phổi phải có hạch nhỏ đường kính trục "
            "ngắn ~ 5 mm, đã biết trên phim chụp PET/CT"
        ),
        "heart.status": "normal",
        "aorta.status": "normal",
        "aorta.wall_calcification": True,
        "coronary.calcification": "none",
        "valve.description": "Vôi hóa nhỏ van động mạch chủ",
        "esophagus.status": "normal",
        "bones.description": (
            "Không thấy tổn thương tiêu xương, đặc xương. Biến đổi thoái hóa dạng gai xương rải "
            "rác các thân đốt sống, không thấy xẹp-trượt"
        ),
        "soft_tissue.status": "normal",
        "neck_base.status": "normal",
        "adrenal.status": "normal",
        "impression.other": (
            "Khối u phổi đã biết thùy trên phổi trái, hiện nghi ngờ có xâm lấn màng phổi, kèm "
            "theo có giãn nhẹ một số nhánh động mạch phổi lân cận tổn thương (cần lưu ý tổn "
            "thương động mạch phổi) - tăng kích thước so với phim đối chiếu. Đề nghị xem xét chụp "
            "CLVT ngực có tiêm đánh giá.\n"
            "Ít dịch mỏng khoang màng phổi trái - Mới xuất hiện so với phim đối chiếu."
        ),
    },
)

SAMPLE_2_BENIGN_CALCIFIED = dict(
    diagnosis="Tăng huyết áp - Rối loạn lipid máu - Tiền Đái tháo đường",
    nodule_ids=(1,),
    # the engine's suggestion: a benign calcified nodule is Lung-RADS 1 (ACR v2022)
    suggestion=LungRadsSuggestion(category="1"),
    values={
        "exam.comparison": "none",
        "exam.dlp_mgy_cm": 101,
        "nodules.1.attenuation": "solid",
        "nodules.1.lobe": "right_lower",
        "nodules.1.mean_diameter_mm": 2,
        "nodules.1.calcification": "benign",
        "nodules.1.evolution": "baseline",
        "airway.nodule": "none",
        "pleura.status": "normal",
        "lymph.mediastinal_hilar": "absent",
        "heart.status": "normal",
        "aorta.status": "normal",
        "aorta.wall_calcification": True,
        "coronary.calcification": "mild",
        "coronary.description": (
            "động mạch vành phải và động mạch liên thất trước, theo đánh giá định tính"
        ),
        "esophagus.status": "normal",
        "bones.description": (
            "Biến đổi thoái hóa cột sống ngực với gai xương rải rác bờ trước thân các đốt sống; "
            "không thấy trượt hay xẹp thân các đốt sống"
        ),
        "soft_tissue.status": "normal",
        "neck_base.status": "normal",
        "adrenal.status": "normal",
        "upper_abdomen.description": (
            "Ghi nhận nhu mô gan giảm tỷ trọng so với nhu mô lách dạng gan nhiễm mỡ"
        ),
        "incidental.description": (
            "Xơ vữa vôi nhỏ động mạch vành phải và động mạch liên thất trước (mức độ nhẹ theo "
            "đánh giá định tính)"
        ),
    },
)

# The normal sample: nothing dictated but the comparison, the diameters and the category; every
# other sentence is a default phrase the physician still has to confirm.
NORMAL = dict(
    template="lungrads-normal",
    values={
        "exam.comparison": "none",
        "lungs.nodule_count": "none",
        "aorta.ascending_diameter_mm": 32,
        "pulmonary_artery.diameter_mm": 24,
        "impression.category": "1",
    },
)

CASES = {
    "sample1_known_cancer": SAMPLE_1_KNOWN_CANCER,
    "sample2_benign_calcified": SAMPLE_2_BENIGN_CALCIFIED,
    "normal": NORMAL,
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_golden_report(name: str) -> None:
    got = document_text(render(**CASES[name]))  # type: ignore[arg-type]
    path = GOLDEN / f"{name}.txt"
    if UPDATE:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(got, encoding="utf-8", newline="\n")
    assert got == path.read_text(encoding="utf-8")


# -- rules -------------------------------------------------------------------------------------


def test_mean_diameter_rounds_half_up_to_one_decimal() -> None:
    # 6.45 and 4.65: half up, where round() would give 6.4 and 4.6
    assert mean_diameter_mm(7.0, 5.9) == 6.5
    assert mean_diameter_mm(5.2, 4.1) == 4.7
    assert mean_diameter_mm(36, 29) == 32.5


def test_dictated_mean_diameter_wins_over_the_axes() -> None:
    doc = render(
        {
            "nodules.1.attenuation": "solid",
            "nodules.1.lobe": "right_upper",
            "nodules.1.size": {"length_mm": 8, "width_mm": 6},
            "nodules.1.mean_diameter_mm": 6.8,
        },
        nodule_ids=(1,),
    )
    assert "kích thước ~ 8 x 6 mm (đường kính trung bình ~ 6.8 mm)" in text(doc, "description")


def test_opacity_of_30_mm_or_more_is_written_as_a_mass() -> None:
    small = {"nodules.1.attenuation": "solid", "nodules.1.mean_diameter_mm": 29.9}
    large = {"nodules.1.attenuation": "solid", "nodules.1.mean_diameter_mm": 30}
    small_lines = text(render(small, nodule_ids=(1,)), "description").splitlines()
    large_lines = text(render(large, nodule_ids=(1,)), "description").splitlines()
    assert "Nốt đặc [vị trí?], đường kính ~ 29.9 mm." in small_lines
    assert "Khối đặc [vị trí?], đường kính ~ 30 mm." in large_lines


def test_part_solid_nodule_without_solid_component_is_marked_missing() -> None:
    doc = render(
        {"nodules.1.attenuation": "part_solid", "nodules.1.mean_diameter_mm": 9},
        nodule_ids=(1,),
    )
    assert "phần đặc ~ [phần đặc?]" in text(doc, "description")


def test_nodule_without_attenuation_or_lobe_is_marked_missing() -> None:
    doc = render({"nodules.1.mean_diameter_mm": 5}, nodule_ids=(1,))
    assert "Nốt [tỷ trọng?] [vị trí?], đường kính ~ 5 mm." in text(doc, "description")


def test_evolution_is_asked_only_when_there_is_a_prior_exam() -> None:
    base = {"nodules.1.attenuation": "solid", "nodules.1.mean_diameter_mm": 5}
    with_prior = render({**base, "exam.comparison": "available"}, nodule_ids=(1,))
    without = render({**base, "exam.comparison": "none"}, nodule_ids=(1,))
    assert "[diễn biến?]" in text(with_prior, "description")
    assert "[diễn biến?]" not in text(without, "description")


def test_growing_nodule_prints_its_prior_size() -> None:
    doc = render(
        {
            "exam.comparison": "available",
            "exam.comparison_date": "01/12/2025",
            "nodules.1.attenuation": "solid",
            "nodules.1.lobe": "left_lower",
            "nodules.1.mean_diameter_mm": 9,
            "nodules.1.evolution": "growing",
            "nodules.1.prior_size": {"length_mm": 7, "width_mm": 6},
        },
        nodule_ids=(1,),
    )
    assert f"{DASH} tăng kích thước so với phim đối chiếu (trước ~ 7 x 6 mm)." in text(
        doc, "description"
    )


def test_physician_category_wins_over_the_engine() -> None:
    doc = render(
        {"impression.category": "4A", "nodules.1.attenuation": "solid"},
        nodule_ids=(1,),
        suggestion=LungRadsSuggestion(category="3"),
    )
    conclusion = text(doc, "conclusion")
    assert "phân loại Lung-RADS 4A" in conclusion
    assert "Lung-RADS 3" not in conclusion


def test_engine_category_is_printed_as_a_suggestion() -> None:
    doc = render({}, suggestion=LungRadsSuggestion(category="2"))
    spans = [sp for s in doc.sections for line in s.lines for sp in line.spans]
    level = next(sp for sp in spans if sp.field == "impression.category")
    assert (level.text, level.status) == ("2", SpanStatus.SUGGESTED)


def test_missing_category_is_marked() -> None:
    assert "Phân loại Lung-RADS: [phân loại Lung-RADS?]." in text(render({}), "conclusion")


def test_s_modifier_follows_the_physician_then_the_engine() -> None:
    engine = LungRadsSuggestion(category="2", s_modifier=True)
    assert "Lung-RADS 2S" in text(render({}, suggestion=engine), "conclusion")
    off = render({"incidental.significant": False}, suggestion=engine)
    assert "Lung-RADS 2 " in text(off, "conclusion")


def test_known_lung_cancer_prints_no_lung_rads_category() -> None:
    doc = render(
        {"exam.known_lung_cancer": True, "impression.category": "4B"},
        suggestion=LungRadsSuggestion(category="4B"),
    )
    conclusion = text(doc, "conclusion")
    assert "Lung-RADS" not in conclusion
    assert "[kết luận?]" in conclusion


def test_category_1_with_a_benign_nodule_does_not_say_there_is_no_nodule() -> None:
    doc = render(
        {"nodules.1.attenuation": "solid", "nodules.1.calcification": "benign"},
        nodule_ids=(1,),
        suggestion=LungRadsSuggestion(category="1"),
    )
    assert "Không có nốt nhu mô phổi" not in text(doc, "conclusion")


def test_management_default_until_the_physician_picks() -> None:
    default = render({"impression.category": "3"})
    assert "Khuyến nghị: CLVT liều thấp sau 6 tháng." in text(default, "conclusion")
    assert "recommendation" in default.defaults_in_use
    picked = render({"impression.category": "3", "recommendation": ["ldct_6m", "pet_ct"]})
    assert "Khuyến nghị: CLVT liều thấp sau 6 tháng; PET/CT." in text(picked, "conclusion")
    assert "recommendation" not in picked.defaults_in_use


def test_airway_nodule_replaces_the_normal_sentence() -> None:
    doc = render({"airway.nodule": "segmental_or_proximal"})
    description = text(doc, "description")
    assert "Nốt trong lòng khí - phế quản từ phân thùy trở lên." in description
    assert "đường dẫn khí bình thường" not in description


def test_undictated_organs_print_marked_defaults() -> None:
    doc = render({}, template="lungrads-normal")
    assert "pleura" in doc.defaults_in_use
    assert "breast" in doc.defaults_in_use
    confirmed = render({}, template="lungrads-normal", confirmed_defaults=("pleura",))
    assert "pleura" not in confirmed.defaults_in_use


def test_disabled_block_is_not_printed() -> None:
    assert "Tuyến vú" not in text(render({}, template="lungrads-nodule"), "description")


def test_template_phrase_overrides_the_default() -> None:
    tpl = TEMPLATES["lungrads-normal"].model_copy(
        update={"phrases": {"category_version": "dựa trên Lung-RADS phiên bản 2.0"}}
    )
    doc = render_lung_report(
        LungReportContext(
            template=tpl,
            order=ORDER,
            fields=fields({"impression.category": "2"}),
            nodule_ids=(),
            wording=WORDING,
        )
    )
    assert "dựa trên Lung-RADS phiên bản 2.0." in text(doc, "conclusion")


def test_edited_section_replaces_rendered_lines() -> None:
    doc = render({}, section_edits={"conclusion": "Kết luận viết tay."})
    assert text(doc, "conclusion") == "Kết luận viết tay."
    assert "conclusion_other" not in doc.defaults_in_use


def test_dose_line_is_marked_missing_when_not_dictated() -> None:
    assert "Tổng liều tia DLP: [DLP?]" in text(render({}), "technique")


# -- wording from the pack ---------------------------------------------------------------------


def test_pack_gives_every_phrase_the_renderer_prints() -> None:
    for key in PHRASE_FIELDS:
        assert WORDING.phrases(key), key
    assert set(WORDING.categories) == {"0", "1", "2", "3", "4A", "4B", "4X"}
    assert not any(c.management.endswith(".") for c in WORDING.categories.values())


def test_pack_phrase_reaches_the_report() -> None:
    doc = render({"nodules.1.attenuation": "solid", "nodules.1.lobe": "lingula"}, nodule_ids=(1,))
    assert "Nốt đặc thùy lưỡi phổi trái" in text(doc, "description")


def test_pack_without_a_needed_phrase_is_refused() -> None:
    raw = yaml.safe_load(LUNGRADS_ONTOLOGY.read_text(encoding="utf-8"))
    del raw["fields"]["nodule.margin"]["values"]["spiculated"]["report"]
    del raw["assessment"]["categories"][3]["management"]
    with pytest.raises(ValueError) as err:
        wording_from_pack(raw)
    assert "nodule.margin.spiculated" in str(err.value)
    assert "category 3" in str(err.value)


def test_a_long_and_short_axis_size_is_read_like_the_other_dims() -> None:
    # the pack's nodule.size is "trục dài x trục ngắn"; the app stores it as long_mm / short_mm
    assert dims_list({"long_mm": 9.0, "short_mm": 7.0}) == [9.0, 7.0]
    assert dims_list({"long_mm": 4.0, "short_mm": None}) == [4.0]
