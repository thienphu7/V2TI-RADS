"""Lung-RADS v2022 category cases T01-T47 (docs/forms/lungrads/doi-chieu-ontology-pr90.md §4)
and the RAD at Hand calculator rows (§5), in the pack ontology's field names and rule ids.
Synthetic measurements only.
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
    AirwayNodule,
    AssessmentStatus,
    Attenuation,
    Calcification,
    CalcificationPattern,
    Category,
    Comparison,
    CoronaryCalcification,
    CystChange,
    CystType,
    Dims,
    Evolution,
    ExamAssessment,
    ExamInput,
    Fat,
    FollowUpType,
    FullyEvaluable,
    Juxtapleural,
    Lesion,
    LymphNodes,
    Margin,
    NoduleInput,
    Notice,
    OtherLungFinding,
    RecommendationKey,
    RuleId,
    Shape2D,
    SuspiciousFeature,
    ZeroReason,
)
from app.domain.lungrads.rules import LUNGRADS_2022

EXAM_DATE = date(2026, 12, 8)
YEAR_AGO = date(2025, 12, 8)

C0, C1, C2, C3 = Category.C0, Category.C1, Category.C2, Category.C3
C4A, C4B = Category.C4A, Category.C4B
BASE, NEW, GROW, STABLE = Evolution.BASELINE, Evolution.NEW, Evolution.GROWING, Evolution.STABLE
SEG, SUBSEG = AirwayNodule.SEGMENTAL_OR_PROXIMAL, AirwayNodule.SUBSEGMENTAL
THICK, MULTI = CystType.THICK_WALLED, CystType.MULTILOCULAR
R = RuleId


def nodule(attenuation: Attenuation | None, mean: float | None = None, **kw: Any) -> NoduleInput:
    if mean is not None:
        kw["mean_diameter_mm"] = mean
    return NoduleInput(attenuation=attenuation, **kw)


def solid(mean: float | None = None, **kw: Any) -> NoduleInput:
    return nodule(Attenuation.SOLID, mean, **kw)


def part_solid(mean: float, solid_component: float | None = None, **kw: Any) -> NoduleInput:
    return nodule(Attenuation.PART_SOLID, mean, solid_component_mm=solid_component, **kw)


def ggn(mean: float, **kw: Any) -> NoduleInput:
    return nodule(Attenuation.GROUND_GLASS, mean, **kw)


def airway(level: AirwayNodule | None, **kw: Any) -> NoduleInput:
    return NoduleInput(lesion=Lesion.AIRWAY, airway_nodule=level, **kw)


def cyst(kind: CystType | None, change: CystChange | None = None, **kw: Any) -> NoduleInput:
    return NoduleInput(lesion=Lesion.CYST, cyst_type=kind, cyst_change=change, **kw)


def exam(*nodules: NoduleInput, **kw: Any) -> ExamInput:
    return ExamInput(exam_date=EXAM_DATE, nodules=nodules, **kw)


def grown(*nodules: NoduleInput) -> ExamInput:
    """An exam compared with one a year ago."""
    return exam(*nodules, comparison=Comparison.AVAILABLE, comparison_date=YEAR_AGO)


def fired(result: ExamAssessment) -> set[RuleId]:
    rules = set(result.rules)
    for a in result.nodules:
        rules.update(a.rules)
    return rules


JUXTA: dict[str, Any] = {
    "juxtapleural": Juxtapleural.PERIFISSURAL,
    "shape_2d": Shape2D.TRIANGULAR,
    "size": Dims(long_mm=9, short_mm=6),
}

# id, exam, expected exam category (None = not applicable), a rule that must fire
SPEC_CASES = [
    pytest.param(exam(), C1, R.E1_NO_NODULES, id="T01"),
    pytest.param(
        exam(nodule(None, 2, calcification_pattern=(CalcificationPattern.DIFFUSE,))),
        C1,
        R.N1_CALC,
        id="T02",
    ),
    pytest.param(exam(solid(9, fat=Fat.PRESENT)), C1, R.N1_FAT, id="T03"),
    pytest.param(
        exam(solid(margin=Margin.SMOOTH, evolution=BASE, **JUXTA)), C2, R.N2_JUXTAPLEURAL, id="T04"
    ),
    pytest.param(
        exam(solid(margin=Margin.SPICULATED, evolution=BASE, **JUXTA)),
        C3,
        R.N3_SOLID_BASELINE,
        id="T05",
    ),
    pytest.param(exam(solid(5.9, evolution=BASE)), C2, R.N2_SOLID_BASELINE, id="T06"),
    pytest.param(
        exam(solid(size=Dims(long_mm=7, short_mm=5), evolution=BASE)),
        C3,
        R.N3_SOLID_BASELINE,
        id="T07",
    ),
    pytest.param(exam(solid(10, evolution=BASE)), C4A, R.N4A_SOLID_BASELINE, id="T08"),
    pytest.param(exam(solid(16, evolution=BASE)), C4B, R.N4B_SOLID_BASELINE, id="T09"),
    pytest.param(exam(solid(3.5, evolution=NEW)), C2, R.N2_SOLID_NEW, id="T10"),
    pytest.param(exam(solid(5, evolution=NEW)), C3, R.N3_SOLID_NEW, id="T11"),
    pytest.param(exam(solid(7, evolution=NEW)), C4A, R.N4A_SOLID_NEW, id="T12"),
    pytest.param(exam(solid(9, evolution=NEW)), C4B, R.N4B_SOLID_NEW_GROWING, id="T13"),
    pytest.param(
        grown(solid(7.8, evolution=GROW, prior_size=Dims(long_mm=6.0))),
        C4A,
        R.N4A_SOLID_GROWING,
        id="T14",
    ),
    pytest.param(
        grown(solid(8.8, evolution=GROW, prior_size=Dims(long_mm=7.2))),
        C4B,
        R.N4B_SOLID_NEW_GROWING,
        id="T15",
    ),
    pytest.param(
        grown(solid(6.4, prior_size=Dims(long_mm=5.5))), C3, R.N3_SOLID_BASELINE, id="T16"
    ),
    pytest.param(
        grown(solid(9, evolution=Evolution.SLOW_GROWING, prior_size=Dims(long_mm=8))),
        C4B,
        R.N4B_SLOW_GROWING,
        id="T17",
    ),
    pytest.param(exam(part_solid(5, evolution=BASE)), C2, R.N2_PART_SOLID_BASELINE, id="T18"),
    pytest.param(exam(part_solid(12, 4, evolution=BASE)), C3, R.N3_PART_SOLID_BASELINE, id="T19"),
    pytest.param(exam(part_solid(12, 7, evolution=BASE)), C4A, R.N4A_PART_SOLID_BASELINE, id="T20"),
    pytest.param(exam(part_solid(15, 9, evolution=BASE)), C4B, R.N4B_PART_SOLID_BASELINE, id="T21"),
    pytest.param(exam(part_solid(5, evolution=NEW)), C3, R.N3_PART_SOLID_NEW, id="T22"),
    pytest.param(
        exam(part_solid(10, 3, evolution=STABLE, solid_component_evolution=NEW)),
        C4A,
        R.N4A_PART_SOLID_NEW_COMPONENT,
        id="T23",
    ),
    pytest.param(
        exam(
            part_solid(
                10,
                5,
                evolution=STABLE,
                solid_component_evolution=GROW,
                prior_solid_component_mm=3,
            )
        ),
        C4B,
        R.N4B_PART_SOLID_NEW_COMPONENT,
        id="T24",
    ),
    pytest.param(exam(ggn(18, evolution=GROW)), C2, R.N2_GGN_SMALL, id="T25"),
    pytest.param(exam(ggn(32, evolution=BASE)), C3, R.N3_GGN_LARGE, id="T26"),
    pytest.param(exam(ggn(32, evolution=STABLE)), C2, R.N2_GGN_LARGE_STABLE, id="T27"),
    pytest.param(exam(airway(SUBSEG, airway_evolution=BASE)), C2, R.A2_SUBSEGMENTAL, id="T28"),
    pytest.param(exam(airway(SEG, airway_evolution=BASE)), C4A, R.A4A_SEGMENTAL, id="T29"),
    pytest.param(
        exam(
            airway(SEG, airway_evolution=STABLE),
            prior_category=C4A,
            follow_up_type=FollowUpType.FU_3M,
        ),
        C4B,
        R.A4B_PERSISTENT,
        id="T30",
    ),
    pytest.param(exam(cyst(CystType.THIN_WALLED)), C1, R.P5, id="T31"),
    pytest.param(exam(cyst(THICK, CystChange.BASELINE)), C4A, R.C4A_THICK_WALLED, id="T32"),
    pytest.param(
        exam(cyst(THICK, CystChange.GROWING_CYSTIC_COMPONENT)),
        C3,
        R.C3_GROWING_CYSTIC,
        id="T33",
    ),
    pytest.param(
        exam(cyst(MULTI, CystChange.INCREASED_LOCULATION_OR_OPACITY)),
        C4B,
        R.C4B_GROWING_MULTILOCULAR,
        id="T34",
    ),
    pytest.param(
        exam(solid(7, evolution=STABLE), prior_category=C3, follow_up_type=FollowUpType.FU_6M),
        C2,
        R.N2_STEP_FROM_3,
        id="T35",
    ),
    pytest.param(
        exam(
            solid(9, evolution=Evolution.DECREASING),
            prior_category=C4A,
            follow_up_type=FollowUpType.FU_3M,
        ),
        C3,
        R.N3_STEP_FROM_4A,
        id="T36",
    ),
    pytest.param(
        exam(
            airway(
                SEG,
                airway_evolution=STABLE,
                prior_category=C4A,
                follow_up_type=FollowUpType.FU_3M,
            )
        ),
        C4B,
        R.A4B_PERSISTENT,
        id="T37",
    ),
    pytest.param(exam(solid(7), comparison=Comparison.PENDING), C0, R.E0_PRIOR, id="T38"),
    # E0-INFECTION only suggests 0 (notes 10b/10c): the exam keeps its lesion category
    pytest.param(
        exam(lungs_other_findings=(OtherLungFinding.INFECTION,)), C1, R.E0_INFECTION, id="T39"
    ),
    pytest.param(
        exam(
            solid(10, evolution=BASE, margin=Margin.SPICULATED),
            lymph_mediastinal_hilar=LymphNodes.PRESENT,
        ),
        C4A,
        R.X_4X,
        id="T40",
    ),
    pytest.param(
        exam(solid(4, evolution=BASE), aorta_ascending_diameter_mm=45),
        C2,
        R.N2_SOLID_BASELINE,
        id="T41",
    ),
    pytest.param(
        exam(solid(size=Dims(long_mm=36, short_mm=29), evolution=GROW), known_lung_cancer=True),
        None,
        None,
        id="T42",
    ),
    pytest.param(
        exam(solid(5, evolution=BASE), part_solid(12, 7, evolution=BASE)),
        C4A,
        R.N4A_PART_SOLID_BASELINE,
        id="T43",
    ),
    pytest.param(exam(solid(7, evolution=STABLE)), C2, R.P1, id="T44-solid7"),
    pytest.param(exam(solid(10, evolution=STABLE)), C3, R.P1, id="T44-solid10"),
    pytest.param(exam(solid(16, evolution=STABLE)), C4B, R.P1, id="T44-solid16-stays-4B"),
    pytest.param(exam(ggn(32, evolution=GROW)), C3, R.P2, id="T45"),
    pytest.param(
        exam(airway(SUBSEG, mean_diameter_mm=6, airway_evolution=GROW)), C4A, R.P3, id="T46"
    ),
    pytest.param(
        exam(cyst(THICK, CystChange.STABLE), follow_up_type=FollowUpType.FU_3M),
        C3,
        R.P4,
        id="T47-thick",
    ),
    pytest.param(
        exam(cyst(MULTI, CystChange.STABLE), follow_up_type=FollowUpType.FU_3M),
        C3,
        R.P4,
        id="T47-multilocular",
    ),
]


@pytest.mark.parametrize(("case", "category", "rule"), SPEC_CASES)
def test_spec_case_category(
    case: ExamInput, category: Category | None, rule: RuleId | None
) -> None:
    result = assess_exam(case)
    assert result.category == category
    if rule is None:
        assert not result.applicable
        assert fired(result) == set()
    else:
        assert rule in fired(result)
    assert result.rules_version == LUNGRADS_2022.rules_version


def part_solid_12_4(evolution: Evolution) -> ExamInput:
    return exam(part_solid(12, 4, evolution=evolution))


# RAD at Hand calculator v2022 rows (§5) not already covered by T01-T47
WEB_CASES = [
    # new part-solid 5.8 with solid 4.5 matches a 3 and a 4B row: the highest wins
    pytest.param(
        exam(part_solid(5.8, 4.5, evolution=NEW)),
        C4B,
        R.N4B_PART_SOLID_NEW_COMPONENT,
        id="W-highest-row",
    ),
    pytest.param(exam(ggn(32, evolution=NEW)), C3, R.N3_GGN_LARGE, id="W-GGN32-new"),
    pytest.param(
        exam(ggn(32, evolution=Evolution.SLOW_GROWING)),
        C2,
        R.N2_GGN_LARGE_STABLE,
        id="W-GGN32-slow",
    ),
    pytest.param(exam(ggn(6)), C2, R.N2_GGN_SMALL, id="W-GGN6"),
    pytest.param(
        exam(
            solid(
                size=Dims(long_mm=13, short_mm=11),
                margin=Margin.SMOOTH,
                juxtapleural=Juxtapleural.COSTAL_PLEURA,
                shape_2d=Shape2D.OVAL,
                evolution=BASE,
            )
        ),
        C4A,
        R.N4A_SOLID_BASELINE,
        id="W-juxtapleural12-solid-rules",
    ),
    pytest.param(
        exam(airway(SEG, airway_evolution=GROW)), C4B, R.A4B_PERSISTENT, id="W-airway-seg-growing"
    ),
    pytest.param(part_solid_12_4(NEW), C4B, R.N4B_PART_SOLID_NEW_COMPONENT, id="W-PS12-4-new"),
    pytest.param(part_solid_12_4(GROW), C4B, R.N4B_PART_SOLID_NEW_COMPONENT, id="W-PS12-4-growing"),
    pytest.param(part_solid_12_4(STABLE), C2, R.P1, id="W-PS12-4-stable"),
    pytest.param(exam(part_solid(5, 3, evolution=NEW)), C3, R.N3_PART_SOLID_NEW, id="W-PS5-3-new"),
    pytest.param(
        exam(cyst(THICK, CystChange.GROWING_WALL)),
        C4B,
        R.C4B_GROWING_WALL,
        id="W-thick-wall-growing",
    ),
    pytest.param(exam(cyst(MULTI, CystChange.BASELINE)), C4A, R.C4A_MULTILOCULAR, id="W-multi"),
    pytest.param(
        exam(cyst(MULTI, CystChange.GROWING_MULTILOCULAR)),
        C4B,
        R.C4B_GROWING_MULTILOCULAR,
        id="W-multi-growing",
    ),
    pytest.param(
        exam(cyst(MULTI, CystChange.GROWING_CYSTIC_COMPONENT)),
        C4B,
        R.C4B_GROWING_MULTILOCULAR,
        id="W-multi-cystic-part-growing",
    ),
    pytest.param(
        exam(solid(7), lungs_fully_evaluable=FullyEvaluable.NO),
        C0,
        R.E0_NOT_EVALUABLE,
        id="W-not-evaluable",
    ),
]


@pytest.mark.parametrize(("case", "category", "rule"), WEB_CASES)
def test_web_cross_check_category(case: ExamInput, category: Category, rule: RuleId) -> None:
    result = assess_exam(case)
    assert result.category == category
    assert rule in fired(result)


# --- details the category alone does not show ----------------------------------------------


def test_t04_t05_spiculation_takes_the_nodule_out_of_the_juxtapleural_row() -> None:
    a = assess_nodule(solid(margin=Margin.SPICULATED, evolution=BASE, **JUXTA))
    assert a.rules == [R.N3_SOLID_BASELINE, R.X_4X]  # 3 with spiculation: 4X suggested


def test_mean_diameter_rounds_half_up_to_one_decimal() -> None:
    assert mean_diameter(7, 5) == 6.0
    assert mean_diameter(6.3, 6.2) == 6.3  # 6.25
    assert mean_diameter(9, None) == 9.0


def test_single_axis_is_used_with_a_reminder() -> None:
    a = assess_nodule(solid(size=Dims(long_mm=7), evolution=BASE))
    assert a.mean_diameter_mm == 7.0
    assert a.category == C3
    assert Notice.MEAN_FROM_SINGLE_AXIS in a.notices


def test_threshold_is_compared_on_the_rounded_mean() -> None:
    # (5.96 + 5.98) / 2 = 5.97 -> 6.0 -> category 3 (note 4)
    a = assess_nodule(solid(size=Dims(long_mm=5.98, short_mm=5.96), evolution=BASE))
    assert a.category == C3


def test_volume_thresholds_are_used_when_only_volume_is_read() -> None:
    assert assess_nodule(solid(volume_mm3=112, evolution=BASE)).category == C2
    assert assess_nodule(solid(volume_mm3=113, evolution=BASE)).category == C3
    assert assess_nodule(solid(volume_mm3=1767, evolution=BASE)).category == C4B


def test_missing_size_leaves_the_nodule_uncategorized() -> None:
    result = assess_exam(exam(solid(evolution=BASE)))
    a = result.nodules[0]
    assert a.category is None
    assert a.status is AssessmentStatus.INSUFFICIENT
    assert a.missing == ["nodule.mean_diameter_mm"]
    assert result.category == C1
    assert not result.complete


def test_missing_attenuation_leaves_the_nodule_uncategorized() -> None:
    a = assess_nodule(nodule(None, 7, evolution=BASE))
    assert a.category is None
    assert a.missing == ["nodule.attenuation"]


def test_new_small_part_solid_without_solid_component_is_provisional() -> None:
    a = assess_nodule(part_solid(5, evolution=NEW))
    assert a.category == C3
    assert a.status is AssessmentStatus.PROVISIONAL
    assert Notice.SOLID_COMPONENT_NOT_MEASURED in a.notices


def test_part_solid_without_solid_component_at_6mm_is_insufficient() -> None:
    a = assess_nodule(part_solid(12, evolution=BASE))
    assert a.category is None
    assert a.missing == ["nodule.solid_component_mm"]


def test_solid_component_evolution_on_a_solid_nodule_is_not_applicable() -> None:
    a = assess_nodule(solid(5, evolution=BASE, solid_component_evolution=NEW))
    assert a.category == C2
    assert Notice.EVOLUTION_NOT_APPLICABLE in a.notices


def test_t07_mean_is_6_0() -> None:
    a = assess_nodule(solid(size=Dims(long_mm=7, short_mm=5), evolution=BASE))
    assert a.mean_diameter_mm == 6.0


def test_t14_growth_is_confirmed_by_measurements() -> None:
    a = grown(solid(7.8, evolution=GROW, prior_size=Dims(long_mm=6.0)))
    result = assess_exam(a).nodules[0]
    assert result.growth is not None
    assert result.growth.delta == 1.8
    assert result.growth.is_growth is True
    assert result.notices == []


def test_t16_threshold_crossing_without_growth_reclassifies_by_size() -> None:
    a = assess_exam(grown(solid(6.4, prior_size=Dims(long_mm=5.5)))).nodules[0]
    assert a.evolution is STABLE
    assert a.rules == [R.N3_SOLID_BASELINE]
    # the same when the physician dictates "stable" and the prior category was 2
    b = grown(solid(6.4, evolution=STABLE, prior_size=Dims(long_mm=5.5), prior_category=C2))
    assert assess_exam(b).category == C3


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
    a = assess_exam(grown(solid(7.0, evolution=GROW, prior_size=Dims(long_mm=6.0)))).nodules[0]
    assert Notice.GROWTH_BELOW_THRESHOLD in a.notices
    assert a.evolution is GROW
    assert a.category == C4A


def test_measured_growth_dictated_as_stable_warns() -> None:
    a = assess_exam(grown(solid(8.0, evolution=STABLE, prior_size=Dims(long_mm=6.0)))).nodules[0]
    assert Notice.GROWTH_NOT_DICTATED in a.notices
    assert a.evolution is STABLE


def test_undictated_growth_over_more_than_12_months_asks_the_physician() -> None:
    case = exam(solid(8.0, prior_size=Dims(long_mm=6.0)), comparison_date=date(2025, 1, 10))
    a = assess_exam(case).nodules[0]
    assert Notice.GROWTH_INTERVAL_OVER_12_MONTHS in a.notices
    assert a.evolution is STABLE


def test_undictated_growth_within_12_months_is_growth() -> None:
    a = assess_exam(grown(solid(8.0, prior_size=Dims(long_mm=6.0)))).nodules[0]
    assert a.evolution is GROW
    assert a.category == C4B
    assert a.rules == [R.N4B_SOLID_NEW_GROWING]


def test_evolution_conflict_is_silent_when_dictation_matches() -> None:
    growth = growth_check(6.2, 6.0, EXAM_DATE, YEAR_AGO)
    assert evolution_conflict(STABLE, growth) is None


def test_t44_stable_without_prior_category_reminds_the_physician() -> None:
    a = assess_nodule(solid(10, evolution=STABLE))
    assert a.category == C3
    assert a.rules == [R.P1]
    assert Notice.PRIOR_CATEGORY_UNKNOWN in a.notices


def test_p1_stable_category_2_stays_2() -> None:
    result = assess_exam(exam(solid(5, evolution=STABLE), prior_category=C2))
    assert result.category == C2
    assert R.P1 in fired(result)


def test_n2_proven_benign_4b_becomes_2() -> None:
    result = assess_exam(exam(solid(16, evolution=STABLE, proven_benign=True), prior_category=C4B))
    assert result.category == C2
    assert R.N2_PROVEN_BENIGN in fired(result)


def test_p1_infectious_repeat_is_categorized_without_step_down() -> None:
    result = assess_exam(
        exam(
            solid(7, evolution=STABLE),
            prior_category=C0,
            follow_up_type=FollowUpType.FU_1_3M,
        )
    )
    assert result.category == C3
    assert R.P1 in fired(result)


def test_a2_air_content_segmental_airway_is_2() -> None:
    a = assess_nodule(airway(SEG, airway_contains_air=True, airway_evolution=STABLE))
    assert a.category == C2
    assert a.rules == [R.A2_AIR_CONTENT]


def test_a2_air_content_does_not_apply_to_a_subsegmental_airway_nodule() -> None:
    # ontology A2-AIR-CONTENT: segmental or more proximal only (note 11c)
    growing = assess_nodule(
        airway(SUBSEG, airway_contains_air=True, mean_diameter_mm=6, airway_evolution=GROW)
    )
    assert growing.category == C4A
    assert growing.rules == [R.P3, R.N4A_SOLID_GROWING]
    first_seen = assess_nodule(airway(SUBSEG, airway_contains_air=True, airway_evolution=BASE))
    assert first_seen.category == C2
    assert first_seen.rules == [R.A2_SUBSEGMENTAL]


def test_air_content_without_the_airway_level_asks_for_the_level() -> None:
    a = assess_nodule(airway(None, airway_contains_air=True, airway_evolution=STABLE))
    assert a.category is None
    assert a.missing == ["airway.nodule"]


def test_i02_cavitary_nodule_without_attenuation_follows_solid_rules() -> None:
    a = assess_nodule(NoduleInput(cavitary=True, mean_diameter_mm=10, evolution=BASE))
    assert a.category == C4A
    assert a.rules == [R.I02, R.N4A_SOLID_BASELINE]


def test_c4a_cyst_becoming_multilocular_is_4a() -> None:
    a = assess_nodule(cyst(CystType.THIN_WALLED, CystChange.BECAME_MULTILOCULAR))
    assert a.category == C4A
    assert a.rules == [R.C4A_BECAME_MULTILOCULAR]


def test_cyst_without_type_asks_for_it() -> None:
    a = assess_nodule(cyst(None, CystChange.BASELINE))
    assert a.category is None
    assert a.missing == ["cyst.type"]


def test_benign_calcification_overrides_size() -> None:
    a = assess_nodule(
        solid(20, evolution=NEW, calcification_pattern=(CalcificationPattern.POPCORN,))
    )
    assert a.category == C1
    assert a.rules == [R.N1_CALC]


def test_benign_calcification_group_without_a_pattern_is_1() -> None:
    a = assess_nodule(solid(6, evolution=BASE, calcification=Calcification.BENIGN))
    assert a.category == C1
    assert a.rules == [R.N1_CALC]


def test_nonspecific_calcification_follows_size() -> None:
    a = assess_nodule(
        solid(
            10,
            evolution=BASE,
            calcification=Calcification.NONSPECIFIC,
            calcification_pattern=(CalcificationPattern.ECCENTRIC,),
        )
    )
    assert a.category == C4A


def test_t30_segmental_airway_persistent_is_a_referral() -> None:
    result = assess_exam(
        exam(
            airway(SEG, airway_evolution=STABLE),
            prior_category=C4A,
            follow_up_type=FollowUpType.FU_3M,
        )
    )
    assert result.recommendation is RecommendationKey.CLINICAL_REFERRAL


def test_4b_with_a_non_airway_nodule_is_a_diagnostic_workup() -> None:
    result = assess_exam(exam(airway(SEG, airway_evolution=STABLE), solid(16, evolution=BASE)))
    assert result.category == C4B
    assert result.recommendation is RecommendationKey.DIAGNOSTIC_WORKUP


def test_t31_thin_walled_cyst_is_not_categorized() -> None:
    result = assess_exam(exam(cyst(CystType.THIN_WALLED)))
    assert result.nodules[0].status is AssessmentStatus.NOT_CATEGORIZED
    assert result.nodules[0].category is None
    assert result.complete
    assert result.recommendation is RecommendationKey.ANNUAL_LDCT


def test_t38_category_0_keeps_the_nodule_category_for_later() -> None:
    result = assess_exam(exam(solid(7, evolution=BASE), comparison=Comparison.PENDING))
    assert result.nodule_category == C3
    assert result.zero_reasons == [ZeroReason.COMPARISON_PENDING]
    assert result.recommendation is RecommendationKey.COMPARISON_PRIOR


INFECTION = (OtherLungFinding.INFECTION,)


def test_t39_infection_suggests_0_and_keeps_the_size_category() -> None:
    result = assess_exam(exam(solid(10, evolution=BASE), lungs_other_findings=INFECTION))
    assert result.category == C4A
    assert result.zero_reasons == []
    assert result.rules == [R.E0_INFECTION]
    assert result.suggest_0
    assert result.recommendation is RecommendationKey.LDCT_3M
    assert result.follow_up is not None and result.follow_up.months_max == 3


def test_t39_suggested_0_comes_with_the_1_to_3_month_ldct() -> None:
    result = assess_exam(exam(lungs_other_findings=INFECTION))
    assert result.category == C1
    assert result.suggested_recommendation is RecommendationKey.LDCT_1_3M
    assert result.suggested_follow_up is not None
    window = result.suggested_follow_up
    assert (window.months_min, window.months_max) == (1, 3)
    assert (window.earliest, window.latest) == (date(2027, 1, 8), date(2027, 3, 8))


def test_infection_with_a_pending_comparison_is_0_without_a_suggestion() -> None:
    result = assess_exam(exam(comparison=Comparison.PENDING, lungs_other_findings=INFECTION))
    assert result.category == C0
    assert result.zero_reasons == [ZeroReason.COMPARISON_PENDING]
    assert result.rules == [R.E0_PRIOR, R.E0_INFECTION, R.E1_NO_NODULES]
    assert not result.suggest_0
    assert result.suggested_recommendation is None
    assert result.recommendation is RecommendationKey.COMPARISON_PRIOR


def test_no_suggested_0_without_infection() -> None:
    result = assess_exam(exam(solid(10, evolution=BASE)))
    assert not result.suggest_0
    assert result.suggested_recommendation is None
    assert result.suggested_follow_up is None


def test_t40_4x_is_suggested_not_assigned() -> None:
    result = assess_exam(
        exam(
            solid(10, evolution=BASE, margin=Margin.SPICULATED),
            lymph_mediastinal_hilar=LymphNodes.PRESENT,
        )
    )
    assert result.category == C4A
    assert result.suggest_4x
    assert result.nodules[0].suggest_4x


def test_4x_is_not_suggested_below_category_3() -> None:
    result = assess_exam(exam(solid(4, evolution=BASE, margin=Margin.SPICULATED)))
    assert not result.suggest_4x
    assert R.X_4X not in fired(result)


def test_t45_4x_suggested_from_a_suspicious_feature() -> None:
    a = assess_nodule(
        ggn(32, evolution=GROW, suspicious_features=(SuspiciousFeature.GGN_DOUBLING,))
    )
    assert a.suggest_4x
    assert a.rules == [R.P2, R.X_4X]
    assert Notice.CONSIDER_4X_GGN_GROWTH in a.notices


def test_t41_s_is_suggested_not_assigned() -> None:
    result = assess_exam(exam(solid(4, evolution=BASE), aorta_ascending_diameter_mm=45))
    assert result.category == C2
    assert result.suggest_s
    assert result.s_reasons == ["aorta.ascending_diameter_mm"]


@pytest.mark.parametrize(
    ("kw", "reasons"),
    [
        ({"pulmonary_artery_diameter_mm": 31}, ["pulmonary_artery.diameter_mm"]),
        ({"coronary_calcification": CoronaryCalcification.MODERATE}, ["coronary.calcification"]),
        ({"coronary_calcification": CoronaryCalcification.MILD}, []),
        ({"aorta_ascending_diameter_mm": 41.9}, []),
        ({"incidental_significant": True}, ["incidental.significant"]),
    ],
)
def test_s_suggestion_triggers(kw: dict[str, Any], reasons: list[str]) -> None:
    result = assess_exam(exam(**kw))
    assert result.s_reasons == reasons
    assert result.suggest_s is bool(reasons)


def test_t42_known_cancer_is_not_categorized() -> None:
    result = assess_exam(
        exam(solid(size=Dims(long_mm=36, short_mm=29), evolution=GROW), known_lung_cancer=True)
    )
    assert not result.applicable
    assert result.nodules == []
    assert result.rules == []
    assert result.recommendation is RecommendationKey.NOT_APPLICABLE


def test_t43_exam_takes_the_highest_nodule() -> None:
    result = assess_exam(exam(solid(5, evolution=BASE), part_solid(12, 7, evolution=BASE)))
    assert [a.category for a in result.nodules] == [C2, C4A]
    assert [a.position for a in result.nodules] == [1, 2]
    assert result.recommendation is RecommendationKey.LDCT_3M


def test_e1_no_nodules_fires_only_without_nodules() -> None:
    assert assess_exam(exam()).rules == [R.E1_NO_NODULES]
    assert assess_exam(exam(solid(3, evolution=BASE))).rules == []
