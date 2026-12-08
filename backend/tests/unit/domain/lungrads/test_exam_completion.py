"""Lung-RADS values the app computes besides the category.

Volume growth (note 6), the physician's category against the computed one, USPSTF 2021
eligibility (ontology `eligibility`), the S suggestion list (proposal P6) and vessel sizes
(`measurements`), PET/CT and the follow-up date (note 2), the nodule count. Synthetic values only.
"""

from datetime import date
from typing import Any

import pytest

from app.domain.lungrads.assess import assess_exam, assess_nodule, growth_check_volume
from app.domain.lungrads.models import (
    Attenuation,
    BonesStatus,
    Category,
    Comparison,
    Dims,
    Evolution,
    ExamInput,
    GrowthUnit,
    NoduleCount,
    NoduleInput,
    Notice,
    OtherLungFinding,
    RecommendationKey,
    SmokingStatus,
    VesselSize,
)

EXAM_DATE = date(2026, 12, 8)
YEAR_AGO = date(2025, 12, 8)
C2, C3, C4A, C4B, C4X = Category.C2, Category.C3, Category.C4A, Category.C4B, Category.C4X


def solid(mean: float | None = None, **kw: Any) -> NoduleInput:
    return NoduleInput(attenuation=Attenuation.SOLID, mean_diameter_mm=mean, **kw)


def exam(*nodules: NoduleInput, **kw: Any) -> ExamInput:
    return ExamInput(exam_date=EXAM_DATE, nodules=nodules, **kw)


def grown(*nodules: NoduleInput) -> ExamInput:
    """An exam compared with one a year ago."""
    return exam(*nodules, comparison=Comparison.AVAILABLE, comparison_date=YEAR_AGO)


# --- volume growth (note 6, only volumes read) --------------------------------------------------


def test_volume_growth_above_2_mm3_within_12_months_is_growth() -> None:
    check = growth_check_volume(150, 147, EXAM_DATE, YEAR_AGO)
    assert check.unit is GrowthUnit.MM3
    assert check.delta == 3
    assert check.is_growth is True
    assert growth_check_volume(149, 147, EXAM_DATE, YEAR_AGO).is_growth is False


def test_a_volume_only_nodule_grows_from_its_prior_volume() -> None:
    a = assess_exam(grown(solid(volume_mm3=150, prior_volume_mm3=120))).nodules[0]
    assert a.growth is not None and a.growth.unit is GrowthUnit.MM3
    assert a.evolution is Evolution.GROWING
    assert a.category is C4A  # growing solid < 268 mm3 (N4A-SOLID-GROWING)


def test_diameters_win_over_volumes_for_growth() -> None:
    a = assess_exam(
        grown(solid(7.0, prior_size=Dims(long_mm=6.5), volume_mm3=180, prior_volume_mm3=120))
    ).nodules[0]
    assert a.growth is not None and a.growth.unit is GrowthUnit.MM
    assert a.evolution is Evolution.STABLE


def test_mm_growth_reports_its_unit() -> None:
    a = assess_exam(grown(solid(7.8, prior_size=Dims(long_mm=6.0)))).nodules[0]
    assert a.growth is not None
    assert a.growth.unit is GrowthUnit.MM
    assert a.growth.delta == 1.8


# --- the physician's category (nodule.physician_category, impression.category) -----------------


def test_physician_nodule_category_that_differs_is_a_mismatch() -> None:
    a = assess_nodule(solid(7, physician_category=C2), exam())
    assert a.category is C3
    assert a.category_mismatch is True
    assert Notice.CATEGORY_MISMATCH in a.notices


def test_physician_nodule_category_that_agrees_is_no_mismatch() -> None:
    a = assess_nodule(solid(7, physician_category=C3), exam())
    assert a.category_mismatch is False
    assert Notice.CATEGORY_MISMATCH not in a.notices


def test_physician_4x_on_a_category_3_to_4b_nodule_is_the_physicians_upgrade() -> None:
    a = assess_nodule(solid(10, physician_category=C4X), exam())
    assert a.category is C4A
    assert a.category_mismatch is False


def test_physician_4x_on_a_category_2_nodule_is_a_mismatch() -> None:
    assert assess_nodule(solid(4, physician_category=C4X), exam()).category_mismatch is True


def test_a_physician_category_without_a_computed_one_is_not_compared() -> None:
    a = assess_nodule(solid(physician_category=C3), exam())
    assert a.category is None
    assert a.category_mismatch is False


def test_impression_category_is_compared_with_the_exam_category() -> None:
    differs = assess_exam(exam(solid(7), impression_category=C4A))
    assert differs.category is C3
    assert differs.category_mismatch is True
    assert Notice.CATEGORY_MISMATCH in differs.notices
    agrees = assess_exam(exam(solid(7), impression_category=C3))
    assert agrees.category_mismatch is False
    upgraded = assess_exam(exam(solid(10), impression_category=C4X))
    assert upgraded.category_mismatch is False


def test_no_physician_category_is_no_mismatch() -> None:
    result = assess_exam(exam(solid(7)))
    assert result.category_mismatch is False
    assert result.nodules[0].category_mismatch is False


# --- USPSTF 2021 eligibility (exam.uspstf_eligible) ---------------------------------------------


@pytest.mark.parametrize(
    ("history", "eligible"),
    [
        ({"age": 62, "smoking_status": SmokingStatus.CURRENT, "pack_years": 30}, True),
        ({"age": 62, "smoking_status": SmokingStatus.HEAVY, "pack_years": 20}, True),
        (
            {
                "age": 70,
                "smoking_status": SmokingStatus.FORMER,
                "pack_years": 25,
                "years_since_quit": 15,
            },
            True,
        ),
        (
            {
                "age": 70,
                "smoking_status": SmokingStatus.FORMER,
                "pack_years": 25,
                "years_since_quit": 16,
            },
            False,
        ),
        ({"age": 49, "smoking_status": SmokingStatus.CURRENT, "pack_years": 30}, False),
        ({"age": 81, "smoking_status": SmokingStatus.CURRENT, "pack_years": 30}, False),
        ({"age": 50, "smoking_status": SmokingStatus.CURRENT, "pack_years": 19.5}, False),
        ({"age": 80, "smoking_status": SmokingStatus.CURRENT, "pack_years": 20}, True),
        ({"age": 60, "smoking_status": SmokingStatus.NEVER}, False),
    ],
)
def test_uspstf_eligibility(history: dict[str, Any], eligible: bool) -> None:
    result = assess_exam(exam(**history))
    assert result.uspstf_eligible is eligible
    assert result.uspstf_missing == []


def test_uspstf_without_enough_data_is_unknown_and_names_what_is_missing() -> None:
    result = assess_exam(exam(age=65, smoking_status=SmokingStatus.FORMER, pack_years=30))
    assert result.uspstf_eligible is None
    assert result.uspstf_missing == ["exam.years_since_quit"]
    nothing = assess_exam(exam())
    assert nothing.uspstf_eligible is None
    assert nothing.uspstf_missing == ["exam.age_50_80", "exam.smoking_status", "exam.pack_years"]


def test_uspstf_reads_the_age_flag_when_no_age_is_given() -> None:
    history = {"smoking_status": SmokingStatus.CURRENT, "pack_years": 30}
    assert assess_exam(exam(age_50_80=True, **history)).uspstf_eligible is True
    assert assess_exam(exam(age_50_80=False, **history)).uspstf_eligible is False


def test_a_known_failing_criterion_decides_even_with_gaps() -> None:
    result = assess_exam(exam(age=45))
    assert result.uspstf_eligible is False
    assert result.uspstf_missing == []


# --- S suggestion list (P6) and vessel sizes (measurements) --------------------------------------


def test_suspicious_bone_and_a_mass_in_another_organ_suggest_s() -> None:
    result = assess_exam(exam(bones_status=BonesStatus.SUSPICIOUS, extrapulmonary_mass=True))
    assert result.suggest_s is True
    assert result.s_reasons == ["bones.status", "extrapulmonary_mass"]


@pytest.mark.parametrize(
    ("aorta", "size"),
    [(41.9, VesselSize.NORMAL), (42, VesselSize.DILATED), (50, VesselSize.ANEURYSM)],
)
def test_ascending_aorta_size(aorta: float, size: VesselSize) -> None:
    assert assess_exam(exam(aorta_ascending_diameter_mm=aorta)).ascending_aorta is size


def test_pulmonary_artery_size() -> None:
    assert (
        assess_exam(exam(pulmonary_artery_diameter_mm=30.9)).pulmonary_artery is VesselSize.NORMAL
    )
    assert assess_exam(exam(pulmonary_artery_diameter_mm=31)).pulmonary_artery is VesselSize.DILATED
    assert assess_exam(exam()).pulmonary_artery is None


def test_vessel_sizes_are_given_for_a_known_cancer_too() -> None:
    result = assess_exam(exam(known_lung_cancer=True, aorta_ascending_diameter_mm=45))
    assert result.applicable is False
    assert result.ascending_aorta is VesselSize.DILATED


# --- PET/CT and follow-up date (note 2) ---------------------------------------------------------


def test_pet_ct_is_offered_at_4a_with_a_solid_nodule_of_8_mm() -> None:
    result = assess_exam(exam(solid(8)))
    assert result.category is C4A
    assert result.consider_pet_ct is True


def test_pet_ct_is_offered_for_a_solid_component_of_8_mm() -> None:
    nodule = NoduleInput(
        attenuation=Attenuation.PART_SOLID, mean_diameter_mm=12, solid_component_mm=8
    )
    result = assess_exam(exam(nodule))
    assert result.category is C4B
    assert result.consider_pet_ct is True


def test_no_pet_ct_below_8_mm_or_below_4a() -> None:
    growing = assess_exam(exam(solid(7, evolution=Evolution.GROWING)))
    assert growing.category is C4A
    assert growing.consider_pet_ct is False
    big_ggn = assess_exam(
        exam(NoduleInput(attenuation=Attenuation.GROUND_GLASS, mean_diameter_mm=35))
    )
    assert big_ggn.consider_pet_ct is False


def test_pet_ct_uses_the_volume_when_no_diameter_was_read() -> None:
    assert assess_exam(exam(solid(volume_mm3=300))).consider_pet_ct is True


@pytest.mark.parametrize(
    ("nodules", "kw", "months", "earliest", "latest"),
    [
        ((solid(4),), {}, (12, 12), date(2027, 12, 8), date(2027, 12, 8)),
        ((solid(7),), {}, (6, 6), date(2027, 6, 8), date(2027, 6, 8)),
        ((solid(10),), {}, (3, 3), date(2027, 3, 8), date(2027, 3, 8)),
        (
            (),
            {"lungs_other_findings": (OtherLungFinding.INFECTION,)},
            (1, 3),
            date(2027, 1, 8),
            date(2027, 3, 8),
        ),
    ],
)
def test_follow_up_is_counted_from_this_exam(
    nodules: tuple[NoduleInput, ...],
    kw: dict[str, Any],
    months: tuple[int, int],
    earliest: date,
    latest: date,
) -> None:
    follow_up = assess_exam(exam(*nodules, **kw)).follow_up
    assert follow_up is not None
    assert (follow_up.months_min, follow_up.months_max) == months
    assert (follow_up.earliest, follow_up.latest) == (earliest, latest)


def test_follow_up_date_keeps_the_end_of_a_short_month() -> None:
    result = assess_exam(ExamInput(exam_date=date(2026, 8, 31), nodules=(solid(7),)))
    assert result.follow_up is not None
    assert result.follow_up.earliest == date(2027, 2, 28)


def test_no_follow_up_date_without_a_scheduled_ct_or_an_exam_date() -> None:
    workup = assess_exam(exam(solid(16)))
    assert workup.recommendation is RecommendationKey.DIAGNOSTIC_WORKUP
    assert workup.follow_up is None
    undated = assess_exam(ExamInput(nodules=(solid(7),)))
    assert undated.follow_up is not None
    assert undated.follow_up.months_min == 6
    assert undated.follow_up.earliest is None


# --- nodule count (lungs.nodule_count) ----------------------------------------------------------


@pytest.mark.parametrize(
    ("count", "expected"),
    [(0, NoduleCount.NONE), (1, NoduleCount.SINGLE), (3, NoduleCount.MULTIPLE_LT10)],
)
def test_nodule_count_from_the_described_nodules(count: int, expected: NoduleCount) -> None:
    result = assess_exam(exam(*(solid(3) for _ in range(count))))
    assert result.nodule_count is expected


def test_a_dictated_count_is_kept_when_more_nodules_were_seen_than_described() -> None:
    result = assess_exam(exam(solid(3), solid(4), lungs_nodule_count=NoduleCount.MULTIPLE_GT10))
    assert result.nodule_count is NoduleCount.MULTIPLE_GT10
    assert Notice.NODULE_COUNT_MISMATCH not in result.notices


def test_a_dictated_count_below_the_described_nodules_gets_a_notice() -> None:
    result = assess_exam(exam(solid(3), solid(4), lungs_nodule_count=NoduleCount.SINGLE))
    assert result.nodule_count is NoduleCount.SINGLE
    assert Notice.NODULE_COUNT_MISMATCH in result.notices
