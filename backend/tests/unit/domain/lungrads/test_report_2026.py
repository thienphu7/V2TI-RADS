"""What a Lung-RADS v2026 report prints and reminds of beyond the 2022 one. Synthetic values."""

from typing import Any

import pytest

from app.schemas.findings import FieldValue
from tests.unit.domain.lungrads.ontology_data import V2026
from tests.unit.domain.lungrads.test_report_completeness import SYSTEM, SYSTEMS, run

Values = dict[str, FieldValue]
NODULE: Values = {
    "exam.comparison": "none",
    "lungs.nodule_count": "single",
    "nodules.1.attenuation": "solid",
    "nodules.1.lobe": "right_upper",
}


def report(values: Values) -> tuple[str, dict[str, str]]:
    """The text, and the reminders by code."""
    text, issues, _ = run(values, system=SYSTEMS[V2026])
    return text, {i.code: i.message for i in issues}


def test_the_version_is_printed() -> None:
    text, _ = report({**NODULE, "nodules.1.mean_diameter_mm": 9})
    assert "phiên bản 2026" in text and "2022" not in text


def test_the_mean_of_the_two_axes_is_the_one_the_category_rests_on() -> None:
    # 6 x 5 mm: 5.5 rounds to 6 (category 3) or 5 (category 2)
    values: Values = {**NODULE, "nodules.1.size": {"long_mm": 6, "short_mm": 5}}
    text, issues = report(values)
    assert "đường kính trung bình ~ 6 mm" in text
    assert "phân loại Lung-RADS 3" in text
    assert "làm tròn" in issues["LUNGRADS_AWAITING_REVIEW"]
    assert "đường kính trung bình ~ 5.5 mm" in run(values)[0]  # v2022 keeps the tenth


@pytest.mark.parametrize(
    ("field", "value", "phrase"),
    [
        ("pleural_contact", True, "tiếp xúc màng phổi tạng"),
        ("pleural_contact", False, "không tiếp xúc màng phổi tạng"),
        ("pleural_tenting", True, "co kéo màng phổi"),
        ("pleural_tenting", False, "không co kéo màng phổi"),
        ("pet_ct_negative", True, "PET/CT âm tính"),
    ],
)
def test_the_new_nodule_flags_are_printed(field: str, value: bool, phrase: str) -> None:
    text, _ = report({**NODULE, "nodules.1.mean_diameter_mm": 9, f"nodules.1.{field}": value})
    assert f", {phrase}" in text


def test_a_resolved_nodule_asks_for_nothing_and_does_not_leave_nodules_in_the_conclusion() -> None:
    text, issues = report(
        {
            "exam.comparison": "available",
            "exam.comparison_date": "2026-06-01",
            "nodules.1.lobe": "right_upper",
            "nodules.1.prior_category": "4A",
            "nodules.1.resolved": True,
        }
    )
    assert "không còn thấy trên phim này" in text
    assert "tỷ trọng?" not in text and "kích thước?" not in text and "diễn biến?" not in text
    assert "phân loại Lung-RADS 1 " in text
    assert "LUNGRADS_INCOMPLETE" not in issues


def test_the_printed_management_follows_the_recommendation() -> None:
    large: Values = {**NODULE, "nodules.1.mean_diameter_mm": 16}
    assert "PET/CT nếu có nốt đặc" in report(large)[0]
    negative = report({**large, "nodules.1.pet_ct_negative": True})[0]
    assert "Khuyến nghị: Hội chẩn đa chuyên khoa" in negative
    chronic = report(
        {**NODULE, "nodules.1.mean_diameter_mm": 5, "lungs.chronic_nodular_disease": True}
    )[0]
    assert "chuyển khám chuyên khoa vì nghi bệnh dạng nốt mạn tính" in chronic


def view_of(values: Values) -> Any:
    from app.schemas.findings import FieldState, FieldStatus
    from tests.unit.domain.lungrads.test_report_completeness import REPORT

    fields = {
        p: FieldState(path=p, value=v, status=FieldStatus.SUGGESTED) for p, v in values.items()
    }
    ids = [1] if any(p.startswith("nodules.") for p in values) else []
    return SYSTEMS[V2026].assess(REPORT, lambda: None, fields, ids).result["lungrads"]


def test_the_view_gives_the_same_management_text() -> None:
    view = view_of({**NODULE, "nodules.1.mean_diameter_mm": 16, "nodules.1.pet_ct_negative": True})
    assert view.recommendation == "multidisciplinary"
    assert view.recommendation_text.startswith("Hội chẩn đa chuyên khoa")


def test_consolidation_is_reported_and_suggests_category_0() -> None:
    values: Values = {
        "exam.comparison": "none",
        "lungs.nodule_count": "none",
        "lungs.consolidation": "segmental_or_lobar",
    }
    text, issues = report(values)
    assert "Ghi nhận đông đặc phân thùy hoặc thùy phổi" in text
    assert "đông đặc" in issues["LUNGRADS_SUGGEST_0"]
    assert view_of(values).zero_reasons == ["consolidation"]
    text, _ = report({**values, "impression.category": "0"})
    assert "(đông đặc phân thùy hoặc thùy phổi)" in text


def test_a_prior_category_0_and_its_dates_make_this_the_1_to_3_month_ct() -> None:
    view = view_of(
        {
            "exam.comparison": "available",
            "exam.comparison_date": "2026-10-01",
            "exam.prior_category_0": True,
            "nodules.1.attenuation": "solid",
            "nodules.1.mean_diameter_mm": 12,
            "nodules.1.evolution": "new",
        }
    )
    assert (view.follow_up_type, view.category) == ("fu_1_3m", "2")


@pytest.mark.parametrize(
    "prior_zero",
    [
        {},
        {"exam.prior_category_0": False},
        {"exam.prior_category_0": False, "exam.follow_up_type": "fu_1_3m"},
    ],
)
def test_a_short_interval_alone_does_not_apply_the_category_0_exception(
    prior_zero: Values,
) -> None:
    values: Values = {
        **NODULE,
        **prior_zero,
        "exam.comparison": "available",
        "exam.comparison_date": "2026-11-01",
        "nodules.1.mean_diameter_mm": 16,
        "nodules.1.evolution": "new",
        "lungs.consolidation": "segmental_or_lobar",
    }
    view = view_of(values)
    assert view.category == "4B"
    assert view.suggest_0 and "ZERO_NOT_REPEATED" not in view.notices


def test_a_prior_4b_needs_the_alternative_to_workup_to_step_down() -> None:
    values: Values = {
        **NODULE,
        "exam.comparison": "available",
        "exam.comparison_date": "2026-09-01",
        "nodules.1.mean_diameter_mm": 16,
        "nodules.1.evolution": "stable",
        "nodules.1.prior_category": "4B",
    }
    assert view_of(values).category == "4B"
    assert view_of({**values, "exam.follow_up_type": "fu_3m"}).category == "4B"
    scheduled = {**values, "exam.follow_up_type": "fu_3m_instead_of_workup"}
    assert view_of(scheduled).category == "4A"
    assert view_of({**scheduled, "exam.comparison_date": "2026-06-01"}).category == "4B"


@pytest.mark.parametrize(
    "lesion",
    [
        {"nodules.1.attenuation": "solid"},
        {"nodules.1.attenuation": "part_solid", "nodules.1.solid_component_mm": 6},
    ],
)
def test_a_slow_growing_4b_recommends_multidisciplinary_review(lesion: Values) -> None:
    values: Values = {
        **NODULE,
        **lesion,
        "exam.comparison": "available",
        "exam.comparison_date": "2025-12-01",
        "nodules.1.mean_diameter_mm": 16,
        "nodules.1.evolution": "slow_growing",
    }
    view = view_of(values)
    assert view.category == "4B"
    assert "hội chẩn đa chuyên khoa" in view.recommendation_text.casefold()
    assert "hội chẩn đa chuyên khoa" in report(values)[0].casefold()


def test_stated_slow_growth_with_measured_growth_keeps_the_standard_4b_recommendation() -> None:
    view = view_of(
        {
            **NODULE,
            "exam.comparison": "available",
            "exam.comparison_date": "2026-06-01",
            "nodules.1.mean_diameter_mm": 16,
            "nodules.1.prior_size": {"long_mm": 11, "short_mm": 11},
            "nodules.1.evolution": "slow_growing",
        }
    )
    assert (view.category, view.recommendation) == ("4B", "diagnostic_workup")


def test_the_reminders_of_v2026() -> None:
    _, issues = report(
        {
            **NODULE,
            "nodules.1.mean_diameter_mm": 9,
            "nodules.1.juxtapleural": "costal_pleura",
            "nodules.1.margin": "smooth",
            "nodules.1.shape_2d": "oval",
        }
    )
    assert "Nốt 1" in issues["LUNGRADS_JUXTAPLEURAL_UNCONFIRMED"]
    _, issues = report({"cyst.type": "thin_walled", "cyst.component": "solid"})
    assert "LUNGRADS_CYST_COMPONENT_SEPARATE" in issues
    _, issues = report({"lungs.consolidation": "segmental_or_lobar", "exam.prior_category_0": True})
    assert "LUNGRADS_ZERO_NOT_REPEATED" in issues
    _, issues = report(
        {**NODULE, "nodules.1.mean_diameter_mm": 9, "lungs.chronic_nodular_disease": True}
    )
    assert "LUNGRADS_CHRONIC_NODULAR_DISEASE" in issues


def test_a_prior_4b_is_named_in_the_step_reminder() -> None:
    _, issues = report(
        {
            "exam.comparison": "available",
            "nodules.1.attenuation": "solid",
            "nodules.1.mean_diameter_mm": 16,
            "nodules.1.evolution": "stable",
            "nodules.1.prior_category": "4B",
        }
    )
    assert "giữ mức 4B" in issues["LUNGRADS_STEP_INTERVAL_UNKNOWN"]


def test_a_known_cancer_cites_the_note_of_the_version() -> None:
    values: Values = {"exam.known_lung_cancer": True}
    assert "ACR note 9" in report(values)[1]["LUNGRADS_NOT_APPLICABLE"]
    old = {i.code: i.message for i in run(values, system=SYSTEM)[1]}
    assert "ACR note 16" in old["LUNGRADS_NOT_APPLICABLE"]


def test_flags_whose_no_is_a_finding_are_answered_yes_or_no() -> None:
    """Without tenting is what category 1 needs, so "no" is not the same as nothing said."""
    fields = SYSTEMS[V2026].field_definitions()["fields"]
    asked = {key for key, field in fields.items() if field.get("yes_no")}
    assert asked == {"nodule.pleural_contact", "nodule.pleural_tenting"}
    assert not any("yes_no" in f for f in SYSTEM.field_definitions()["fields"].values())
