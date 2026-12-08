"""Lung-RADS v2022 category cases from the physician-review spec (DAC-TA-LUNG-RADS §6, T01-T43)
and the web cross-check rows (§8.2). Synthetic measurements only.
"""

from datetime import date
from typing import Any

import pytest

from app.domain.lungrads.assess import (
    assess_exam,
    assess_nodule,
    evolution_conflict,
    growth_check,
    mean_diameter,
)
from app.domain.lungrads.models import (
    AirwayLevel,
    AssessmentStatus,
    Calcification,
    Category,
    CoronaryCalcification,
    CystChange,
    CystWall,
    Evolution,
    ExamAssessment,
    ExamInput,
    ExamPurpose,
    ExtraSuspicion,
    FollowUpType,
    Margin,
    NoduleInput,
    NoduleType,
    Notice,
    RecommendationKey,
    Shape2D,
    ZeroReason,
)
from app.domain.lungrads.rules import LUNGRADS_2022

EXAM_DATE = date(2026, 12, 8)
YEAR_AGO = date(2025, 12, 8)

C0, C1, C2, C3 = Category.C0, Category.C1, Category.C2, Category.C3
C4A, C4B = Category.C4A, Category.C4B
BASE, NEW, GROW, STABLE = Evolution.BASELINE, Evolution.NEW, Evolution.GROWING, Evolution.STABLE
SEG, SUBSEG = AirwayLevel.SEGMENTAL_OR_PROXIMAL, AirwayLevel.SUBSEGMENTAL


def nodule(kind: NoduleType, mean: float | None = None, **kw: Any) -> NoduleInput:
    if mean is not None:
        kw["mean_mm"] = mean
    return NoduleInput(type=kind, **kw)


def solid(mean: float | None = None, **kw: Any) -> NoduleInput:
    return nodule(NoduleType.SOLID, mean, **kw)


def part_solid(mean: float, solid_mean: float | None = None, **kw: Any) -> NoduleInput:
    return nodule(NoduleType.PART_SOLID, mean, solid_mean_mm=solid_mean, **kw)


def ggn(mean: float, **kw: Any) -> NoduleInput:
    return nodule(NoduleType.NON_SOLID, mean, **kw)


def airway(level: AirwayLevel | None, **kw: Any) -> NoduleInput:
    return nodule(NoduleType.AIRWAY, airway_level=level, **kw)


def cyst(**kw: Any) -> NoduleInput:
    return nodule(NoduleType.ATYPICAL_CYST, **kw)


def exam(*nodules: NoduleInput, **kw: Any) -> ExamInput:
    return ExamInput(exam_date=EXAM_DATE, nodules=nodules, **kw)


def fired(result: ExamAssessment) -> set[str]:
    rules = set(result.rules)
    for a in result.nodules:
        rules.update(a.rules)
    return rules


JUXTA = {"juxtapleural": True, "shape_2d": Shape2D.TRIANGULAR, "long_mm": 9, "short_mm": 6}

# id, exam, expected exam category (None = not applicable), a rule that must fire
SPEC_CASES = [
    pytest.param(exam(), C1, "R1", id="T01"),
    pytest.param(
        exam(nodule(NoduleType.BENIGN_CALCIFIED, 2, calcification=Calcification.BENIGN_COMPLETE)),
        C1,
        "L-B1",
        id="T02",
    ),
    pytest.param(exam(nodule(NoduleType.FAT, 9, fat=True)), C1, "L-B2", id="T03"),
    pytest.param(exam(solid(margin=Margin.SMOOTH, evolution=BASE, **JUXTA)), C2, "L-J1", id="T04"),
    pytest.param(
        exam(solid(margin=Margin.SPICULATED, evolution=BASE, **JUXTA)), C3, "L-S2", id="T05"
    ),
    pytest.param(exam(solid(5.9, evolution=BASE)), C2, "L-S1", id="T06"),
    pytest.param(exam(solid(long_mm=7, short_mm=5, evolution=BASE)), C3, "L-S2", id="T07"),
    pytest.param(exam(solid(10, evolution=BASE)), C4A, "L-S3", id="T08"),
    pytest.param(exam(solid(16, evolution=BASE)), C4B, "L-S4", id="T09"),
    pytest.param(exam(solid(3.5, evolution=NEW)), C2, "L-S5", id="T10"),
    pytest.param(exam(solid(5, evolution=NEW)), C3, "L-S6", id="T11"),
    pytest.param(exam(solid(7, evolution=NEW)), C4A, "L-S7", id="T12"),
    pytest.param(exam(solid(9, evolution=NEW)), C4B, "L-S8", id="T13"),
    pytest.param(
        exam(solid(7.8, evolution=GROW, prior_mean_mm=6.0, prior_date=YEAR_AGO)),
        C4A,
        "L-S9",
        id="T14",
    ),
    pytest.param(
        exam(solid(8.8, evolution=GROW, prior_mean_mm=7.2, prior_date=YEAR_AGO)),
        C4B,
        "L-S8",
        id="T15",
    ),
    pytest.param(exam(solid(6.4, prior_mean_mm=5.5, prior_date=YEAR_AGO)), C3, "R6", id="T16"),
    pytest.param(
        exam(solid(9, evolution=Evolution.SLOW_GROWING, prior_mean_mm=8, prior_date=YEAR_AGO)),
        C4B,
        "L-SG",
        id="T17",
    ),
    pytest.param(exam(part_solid(5, evolution=BASE)), C2, "L-P1", id="T18"),
    pytest.param(exam(part_solid(12, 4, evolution=BASE)), C3, "L-P2", id="T19"),
    pytest.param(exam(part_solid(12, 7, evolution=BASE)), C4A, "L-P3", id="T20"),
    pytest.param(exam(part_solid(15, 9, evolution=BASE)), C4B, "L-P4", id="T21"),
    pytest.param(exam(part_solid(5, evolution=NEW)), C3, "L-P5", id="T22"),
    pytest.param(
        exam(part_solid(10, 3, evolution=Evolution.NEW_SOLID_COMPONENT)), C4A, "L-P6", id="T23"
    ),
    pytest.param(
        exam(part_solid(10, 5, evolution=Evolution.NEW_SOLID_COMPONENT, prior_solid_mean_mm=3)),
        C4B,
        "L-P7",
        id="T24",
    ),
    pytest.param(exam(ggn(18, evolution=GROW)), C2, "L-G1", id="T25"),
    pytest.param(exam(ggn(32, evolution=BASE)), C3, "L-G3", id="T26"),
    pytest.param(exam(ggn(32, evolution=STABLE)), C2, "L-G2", id="T27"),
    pytest.param(exam(airway(SUBSEG, evolution=BASE)), C2, "L-A1", id="T28"),
    pytest.param(exam(airway(SEG, evolution=BASE)), C4A, "L-A2", id="T29"),
    pytest.param(
        exam(
            airway(SEG, evolution=STABLE),
            prior_category=C4A,
            follow_up_type=FollowUpType.FU_3M,
        ),
        C4B,
        "L-A3",
        id="T30",
    ),
    pytest.param(exam(cyst(cyst_wall=CystWall.THIN)), C1, "L-C0", id="T31"),
    pytest.param(exam(cyst(cyst_wall=CystWall.THICK, evolution=BASE)), C4A, "L-C1", id="T32"),
    pytest.param(
        exam(
            cyst(
                cyst_wall=CystWall.THICK,
                evolution=GROW,
                cyst_change=(CystChange.CYSTIC_COMPONENT_GROWING,),
            )
        ),
        C3,
        "L-C4",
        id="T33",
    ),
    pytest.param(
        exam(
            cyst(
                cyst_multilocular=True,
                cyst_change=(CystChange.MORE_LOCULATION_OR_OPACITY,),
            )
        ),
        C4B,
        "L-C6",
        id="T34",
    ),
    pytest.param(
        exam(solid(7, evolution=STABLE), prior_category=C3, follow_up_type=FollowUpType.FU_6M),
        C2,
        "L-F1",
        id="T35",
    ),
    pytest.param(
        exam(
            solid(9, evolution=Evolution.DECREASED),
            prior_category=C4A,
            follow_up_type=FollowUpType.FU_3M,
        ),
        C3,
        "L-F2",
        id="T36",
    ),
    pytest.param(
        exam(airway(SEG, evolution=STABLE, prior_category=C4A, follow_up_type=FollowUpType.FU_3M)),
        C4B,
        "L-A3",
        id="T37",
    ),
    pytest.param(exam(solid(7), comparison_pending=True), C0, "R2", id="T38"),
    pytest.param(exam(infectious_suspected=True), C0, "R2", id="T39"),
    pytest.param(
        exam(solid(10, evolution=BASE, margin=Margin.SPICULATED), lymphadenopathy=True),
        C4A,
        "L-S3",
        id="T40",
    ),
    pytest.param(exam(solid(4, evolution=BASE), ascending_aorta_mm=45), C2, "L-S1", id="T41"),
    pytest.param(
        exam(
            solid(long_mm=36, short_mm=29, evolution=GROW),
            purpose=ExamPurpose.KNOWN_CANCER,
        ),
        None,
        "R3",
        id="T42",
    ),
    pytest.param(
        exam(solid(5, evolution=BASE), part_solid(12, 7, evolution=BASE)), C4A, "R1", id="T43"
    ),
]


@pytest.mark.parametrize(("case", "category", "rule"), SPEC_CASES)
def test_spec_case_category(case: ExamInput, category: Category | None, rule: str) -> None:
    result = assess_exam(case)
    assert result.category == category
    assert rule in fired(result)
    assert result.rules_version == "ACR-LungRADS-2022"


def solid_stable(mean: float) -> ExamInput:
    return exam(solid(mean, evolution=STABLE))


def part_solid_12_4(evolution: Evolution) -> ExamInput:
    return exam(part_solid(12, 4, evolution=evolution))


def multilocular(**kw: Any) -> ExamInput:
    return exam(cyst(cyst_multilocular=True, **kw))


# RAD at Hand calculator v2022 rows (spec §8.2) not already covered by T01-T43
WEB_CASES = [
    # L-F5 (revised): stable, prior category unknown -> one step below the size category
    pytest.param(solid_stable(7), C2, "L-F5", id="W-LF5-solid7"),
    pytest.param(solid_stable(10), C3, "L-F5", id="W-LF5-solid10"),
    pytest.param(solid_stable(16), C4B, "L-F5", id="W-LF5-solid16-stays-4B"),
    # L-A5 (added): growing subsegmental airway nodule -> solid rules
    pytest.param(exam(airway(SUBSEG, mean_mm=6, evolution=GROW)), C4A, "L-A5", id="W-LA5"),
    # R0: new part-solid 5.8 with solid 4.5 matches L-P5 (3) and L-P7 (4B)
    pytest.param(exam(part_solid(5.8, 4.5, evolution=NEW)), C4B, "R0", id="W-R0"),
    # L-G4: growing GGN >= 30 mm
    pytest.param(exam(ggn(32, evolution=GROW)), C3, "L-G4", id="W-LG4"),
    pytest.param(exam(ggn(32, evolution=NEW)), C3, "L-G3", id="W-GGN32-new"),
    pytest.param(exam(ggn(32, evolution=Evolution.SLOW_GROWING)), C2, "L-G2", id="W-GGN32-slow"),
    pytest.param(exam(ggn(6)), C2, "L-G1", id="W-GGN6"),
    pytest.param(
        exam(
            solid(
                long_mm=13,
                short_mm=11,
                margin=Margin.SMOOTH,
                juxtapleural=True,
                shape_2d=Shape2D.OVAL,
                evolution=BASE,
            )
        ),
        C4A,
        "L-S3",
        id="W-juxtapleural12-solid-rules",
    ),
    pytest.param(exam(airway(SEG, evolution=GROW)), C4B, "L-A3", id="W-airway-seg-growing"),
    pytest.param(part_solid_12_4(NEW), C4B, "L-P7", id="W-PS12-4-new"),
    pytest.param(part_solid_12_4(GROW), C4B, "L-P7", id="W-PS12-4-growing"),
    pytest.param(part_solid_12_4(STABLE), C2, "L-F5", id="W-PS12-4-stable"),
    pytest.param(exam(part_solid(5, 3, evolution=NEW)), C3, "L-P5", id="W-PS5-3-new"),
    pytest.param(
        exam(cyst(cyst_wall=CystWall.THICK, evolution=STABLE)), C3, "L-F5", id="W-thick-stable"
    ),
    pytest.param(
        exam(cyst(cyst_wall=CystWall.THICK, cyst_change=(CystChange.WALL_GROWING,))),
        C4B,
        "L-C5",
        id="W-thick-wall-growing",
    ),
    pytest.param(multilocular(evolution=BASE), C4A, "L-C2", id="W-multi-baseline"),
    pytest.param(multilocular(evolution=STABLE), C3, "L-F5", id="W-multi-stable"),
    pytest.param(
        multilocular(cyst_change=(CystChange.CYSTIC_COMPONENT_GROWING,)),
        C4B,
        "L-C6",
        id="W-multi-growing",
    ),
    pytest.param(exam(solid(7), fully_evaluable=False), C0, "R2", id="W-not-evaluable"),
]


@pytest.mark.parametrize(("case", "category", "rule"), WEB_CASES)
def test_web_cross_check_category(case: ExamInput, category: Category, rule: str) -> None:
    result = assess_exam(case)
    assert result.category == category
    assert rule in fired(result)


# --- details the category alone does not show ----------------------------------------------


def test_mean_diameter_rounds_half_up_to_one_decimal() -> None:
    assert mean_diameter(7, 5) == 6.0
    assert mean_diameter(6.3, 6.2) == 6.3  # 6.25
    assert mean_diameter(9, None) == 9.0


def test_single_axis_is_used_with_a_reminder() -> None:
    a = assess_nodule(solid(long_mm=7, evolution=BASE))
    assert a.mean_mm == 7.0
    assert a.category == C3
    assert Notice.MEAN_FROM_SINGLE_AXIS in a.notices


def test_threshold_is_compared_on_the_rounded_mean() -> None:
    # (5.96 + 5.98) / 2 = 5.97 -> 6.0 -> category 3 (R4)
    assert assess_nodule(solid(long_mm=5.98, short_mm=5.96, evolution=BASE)).category == C3


def test_volume_thresholds_are_used_when_only_volume_is_read() -> None:
    assert assess_nodule(solid(volume_mm3=112, evolution=BASE)).category == C2
    assert assess_nodule(solid(volume_mm3=113, evolution=BASE)).category == C3
    assert assess_nodule(solid(volume_mm3=1767, evolution=BASE)).category == C4B


def test_missing_size_leaves_the_nodule_uncategorized() -> None:
    result = assess_exam(exam(solid(evolution=BASE)))
    a = result.nodules[0]
    assert a.category is None
    assert a.status is AssessmentStatus.INSUFFICIENT
    assert a.missing == ["mean_mm"]
    assert result.category == C1
    assert not result.complete


def test_new_small_part_solid_without_solid_component_is_provisional() -> None:
    a = assess_nodule(part_solid(5, evolution=NEW))
    assert a.category == C3
    assert a.status is AssessmentStatus.PROVISIONAL
    assert Notice.SOLID_COMPONENT_NOT_MEASURED in a.notices


def test_part_solid_without_solid_component_at_6mm_is_insufficient() -> None:
    a = assess_nodule(part_solid(12, evolution=BASE))
    assert a.category is None
    assert a.missing == ["solid_mean_mm"]


def test_t07_mean_is_6_0() -> None:
    assert assess_nodule(solid(long_mm=7, short_mm=5, evolution=BASE)).mean_mm == 6.0


def test_t14_growth_is_confirmed_by_measurements() -> None:
    a = assess_nodule(
        solid(7.8, evolution=GROW, prior_mean_mm=6.0, prior_date=YEAR_AGO),
        exam(),
    )
    assert a.growth is not None
    assert a.growth.delta_mm == 1.8
    assert a.growth.is_growth is True
    assert "R5" in a.rules
    assert a.notices == []


def test_t16_threshold_crossing_without_growth_reclassifies_by_size() -> None:
    a = assess_nodule(solid(6.4, prior_mean_mm=5.5, prior_date=YEAR_AGO), exam())
    assert a.evolution is STABLE
    assert a.rules == ["L-S2", "R6"]
    # the same when the physician dictates "stable"
    b = assess_nodule(
        solid(6.4, evolution=STABLE, prior_mean_mm=5.5, prior_date=YEAR_AGO, prior_category=C2),
        exam(),
    )
    assert b.category == C3


def test_growth_check_threshold_and_window() -> None:
    within = growth_check(7.6, 6.0, EXAM_DATE, YEAR_AGO)
    assert within.is_growth is True
    exactly = growth_check(7.5, 6.0, EXAM_DATE, YEAR_AGO)
    assert exactly.is_growth is False  # growth means > 1.5 mm
    late = growth_check(8.0, 6.0, EXAM_DATE, date(2025, 6, 1))
    assert late.within_window is False
    assert late.is_growth is False
    undated = growth_check(8.0, 6.0, None, None)
    assert undated.is_growth is None


def test_dictated_growth_below_threshold_warns_and_keeps_the_dictation() -> None:
    a = assess_nodule(solid(7.0, evolution=GROW, prior_mean_mm=6.0, prior_date=YEAR_AGO), exam())
    assert Notice.GROWTH_BELOW_THRESHOLD in a.notices
    assert a.evolution is GROW
    assert a.category == C4A
    assert "R5" not in a.rules


def test_measured_growth_dictated_as_stable_warns() -> None:
    a = assess_nodule(solid(8.0, evolution=STABLE, prior_mean_mm=6.0, prior_date=YEAR_AGO), exam())
    assert Notice.GROWTH_NOT_DICTATED in a.notices
    assert a.evolution is STABLE


def test_undictated_growth_over_more_than_12_months_asks_the_physician() -> None:
    a = assess_nodule(solid(8.0, prior_mean_mm=6.0, prior_date=date(2025, 1, 10)), exam())
    assert Notice.GROWTH_INTERVAL_OVER_12_MONTHS in a.notices
    assert a.evolution is STABLE


def test_undictated_growth_within_12_months_is_growth() -> None:
    a = assess_nodule(solid(8.0, prior_mean_mm=6.0, prior_date=YEAR_AGO), exam())
    assert a.evolution is GROW
    assert a.category == C4B
    assert "R5" in a.rules


def test_evolution_conflict_is_silent_when_dictation_matches() -> None:
    growth = growth_check(6.2, 6.0, EXAM_DATE, YEAR_AGO)
    assert evolution_conflict(STABLE, growth) is None


def test_stable_without_prior_category_reminds_the_physician() -> None:
    a = assess_nodule(solid(10, evolution=STABLE))
    assert a.category == C3
    assert Notice.PRIOR_CATEGORY_UNKNOWN in a.notices


def test_l_f4_stable_category_2_stays_2() -> None:
    result = assess_exam(exam(solid(5, evolution=STABLE), prior_category=C2))
    assert result.category == C2
    assert "L-F4" in fired(result)


def test_l_f3_4b_proven_benign_becomes_2() -> None:
    result = assess_exam(exam(solid(16, evolution=STABLE, proven_benign=True), prior_category=C4B))
    assert result.category == C2
    assert "L-F3" in fired(result)


def test_l_f6_infectious_repeat_is_categorized_without_step_down() -> None:
    result = assess_exam(
        exam(
            solid(7, evolution=STABLE),
            prior_category=C0,
            follow_up_type=FollowUpType.FU_1_3M,
        )
    )
    assert result.category == C3
    assert "L-F6" in fired(result)


def test_l_a4_airway_with_air_and_no_soft_tissue_is_2() -> None:
    a = assess_nodule(airway(SEG, airway_air_no_soft_tissue=True, evolution=STABLE))
    assert a.category == C2
    assert a.rules == ["L-A4"]


def test_l_c8_cavitary_nodule_follows_solid_rules() -> None:
    a = assess_nodule(cyst(cavitary=True, mean_mm=10, evolution=BASE))
    assert a.category == C4A
    assert a.rules == ["L-C8", "L-S3"]


def test_l_c3_cyst_becoming_multilocular_is_4a() -> None:
    a = assess_nodule(cyst(cyst_wall=CystWall.THIN, cyst_change=(CystChange.BECAME_MULTILOCULAR,)))
    assert a.category == C4A


def test_benign_calcification_overrides_size() -> None:
    a = assess_nodule(solid(20, evolution=NEW, calcification=Calcification.BENIGN_POPCORN))
    assert a.category == C1
    assert a.rules == ["L-B1"]


def test_nonspecific_calcification_follows_size() -> None:
    a = assess_nodule(solid(10, evolution=BASE, calcification=Calcification.NONSPECIFIC_ECCENTRIC))
    assert a.category == C4A


def test_t30_segmental_airway_persistent_is_a_referral() -> None:
    result = assess_exam(
        exam(airway(SEG, evolution=STABLE), prior_category=C4A, follow_up_type=FollowUpType.FU_3M)
    )
    assert result.recommendation is RecommendationKey.AIRWAY_REFERRAL


def test_4b_with_a_non_airway_nodule_is_a_diagnostic_workup() -> None:
    result = assess_exam(exam(airway(SEG, evolution=STABLE), solid(16, evolution=BASE)))
    assert result.category == C4B
    assert result.recommendation is RecommendationKey.DIAGNOSTIC_WORKUP


def test_t31_thin_walled_cyst_is_not_categorized() -> None:
    result = assess_exam(exam(cyst(cyst_wall=CystWall.THIN)))
    assert result.nodules[0].status is AssessmentStatus.NOT_CATEGORIZED
    assert result.nodules[0].category is None
    assert result.complete
    assert result.recommendation is RecommendationKey.LDCT_12_MONTHS


def test_t38_category_0_keeps_the_nodule_category_for_later() -> None:
    result = assess_exam(exam(solid(7, evolution=BASE), comparison_pending=True))
    assert result.nodule_category == C3
    assert result.zero_reasons == [ZeroReason.COMPARISON_PENDING]
    assert result.recommendation is RecommendationKey.COMPARE_PRIOR


def test_t39_infectious_recommends_1_to_3_month_ldct() -> None:
    result = assess_exam(exam(infectious_suspected=True))
    assert result.recommendation is RecommendationKey.LDCT_1_3_MONTHS


def test_t40_4x_is_suggested_not_assigned() -> None:
    result = assess_exam(
        exam(solid(10, evolution=BASE, margin=Margin.SPICULATED), lymphadenopathy=True)
    )
    assert result.category == C4A
    assert result.suggest_4x
    assert result.nodules[0].suggest_4x


def test_4x_is_not_suggested_below_category_3() -> None:
    result = assess_exam(exam(solid(4, evolution=BASE, margin=Margin.SPICULATED)))
    assert not result.suggest_4x


def test_4x_suggested_from_an_extra_suspicion() -> None:
    a = assess_nodule(
        ggn(32, evolution=GROW, extra_suspicion=(ExtraSuspicion.GGN_DOUBLED_IN_ONE_YEAR,))
    )
    assert a.suggest_4x
    assert Notice.CONSIDER_4X_GGN_GROWTH in a.notices


def test_t41_s_is_suggested_not_assigned() -> None:
    result = assess_exam(exam(solid(4, evolution=BASE), ascending_aorta_mm=45))
    assert result.category == C2
    assert result.suggest_s
    assert result.s_reasons == ["ascending_aorta"]


@pytest.mark.parametrize(
    ("kw", "reasons"),
    [
        ({"pulmonary_artery_mm": 31}, ["pulmonary_artery"]),
        ({"coronary_calcification": CoronaryCalcification.MODERATE}, ["coronary_calcification"]),
        ({"coronary_calcification": CoronaryCalcification.MILD}, []),
        ({"ascending_aorta_mm": 41.9}, []),
        ({"s_findings": True}, ["s_findings"]),
    ],
)
def test_s_suggestion_triggers(kw: dict[str, Any], reasons: list[str]) -> None:
    result = assess_exam(exam(**kw))
    assert result.s_reasons == reasons
    assert result.suggest_s is bool(reasons)


def test_t42_known_cancer_is_not_categorized() -> None:
    result = assess_exam(
        exam(solid(long_mm=36, short_mm=29, evolution=GROW), purpose=ExamPurpose.KNOWN_CANCER)
    )
    assert not result.applicable
    assert result.nodules == []
    assert result.recommendation is RecommendationKey.NOT_APPLICABLE


def test_t43_exam_takes_the_highest_nodule() -> None:
    result = assess_exam(exam(solid(5, evolution=BASE), part_solid(12, 7, evolution=BASE)))
    assert [a.category for a in result.nodules] == [C2, C4A]
    assert [a.position for a in result.nodules] == [1, 2]
    assert result.recommendation is RecommendationKey.LDCT_3_MONTHS


def test_thresholds_table_holds_mm_and_mm3() -> None:
    table = {k: (t.mm, t.mm3) for k, t in LUNGRADS_2022.size_thresholds.items()}
    assert sorted(table.values()) == [
        (4, 34),
        (6, 113),
        (8, 268),
        (10, 524),
        (15, 1767),
        (30, 14137),
    ]
