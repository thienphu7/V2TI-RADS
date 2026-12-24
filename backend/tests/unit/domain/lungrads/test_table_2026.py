"""Lung-RADS v2026 categories written out by hand, on both sides of each limit.

The cross-check builds its inputs from the pack; these cases are typed from the ACR table and
notes instead, so an error copied into the pack is not repeated here. Cases marked with a P rule
are the team's proposals where the ACR text has a gap (`awaiting_review` of the pack).
Synthetic values only.
"""

from datetime import date
from typing import Any

import pytest

from app.domain.lungrads.assess import assess_exam, assess_nodule, recommendation_for
from app.domain.lungrads.models import (
    AssessmentStatus,
    Category,
    ExamAssessment,
    ExamInput,
    NoduleAssessment,
    NoduleInput,
    Notice,
    RecommendationKey,
    RuleId,
    ZeroReason,
)
from app.domain.lungrads.rules import (
    LUNGRADS_2022,
    LUNGRADS_2026,
    LungRadsOntologyError,
)

TODAY, YEAR_AGO = date(2026, 12, 1), date(2025, 12, 1)
JUXTAPLEURAL = {
    "juxtapleural": "costal_pleura",
    "margin": "smooth",
    "shape_2d": "triangular",
    "pleural_contact": True,
    "pleural_tenting": False,
}


def nodule(mm: float | None = None, attenuation: str | None = "solid", **values: Any) -> Any:
    return NoduleInput.model_validate(
        {"attenuation": attenuation, "mean_diameter_mm": mm, **values}
    )


def one(n: NoduleInput, **exam: Any) -> NoduleAssessment:
    return assess_nodule(n, ExamInput.model_validate(exam), rules=LUNGRADS_2026)


def whole(*nodules: NoduleInput, **exam: Any) -> ExamAssessment:
    return assess_exam(ExamInput.model_validate({"nodules": nodules, **exam}), LUNGRADS_2026)


@pytest.mark.parametrize(
    ("evolution", "mm", "category"),
    [
        ("baseline", 5, "2"), ("baseline", 6, "3"), ("baseline", 7, "3"), ("baseline", 8, "4A"),
        ("baseline", 14, "4A"), ("baseline", 15, "4B"),
        ("new", 3, "2"), ("new", 4, "3"), ("new", 5, "3"), ("new", 6, "4A"), ("new", 7, "4A"),
        ("new", 8, "4B"),
        ("growing", 7, "4A"), ("growing", 8, "4B"),
        ("slow_growing", 7, "2"), ("slow_growing", 8, "4B"),
        ("stable", 5, "2"),
    ],
)  # fmt: skip
def test_solid_nodule(evolution: str, mm: float, category: str) -> None:
    assert one(nodule(mm, evolution=evolution)).category == category


@pytest.mark.parametrize(
    ("evolution", "mm", "component", "component_evolution", "category"),
    [
        ("baseline", 5, None, None, "2"), ("stable", 5, None, None, "2"),
        ("baseline", 6, 5, None, "3"), ("baseline", 10, 6, None, "4A"),
        ("baseline", 10, 7, None, "4A"), ("baseline", 10, 8, None, "4B"),
        ("new", 5, 3, None, "3"), ("new", 10, 3, None, "4A"), ("new", 10, 4, None, "4B"),
        ("stable", 10, 3, "growing", "4A"), ("stable", 10, 4, "growing", "4B"),
        ("stable", 10, 4, "slow_growing", "4B"),
    ],
)  # fmt: skip
def test_part_solid_nodule(
    evolution: str,
    mm: float,
    component: float | None,
    component_evolution: str | None,
    category: str,
) -> None:
    n = nodule(
        mm,
        "part_solid",
        evolution=evolution,
        solid_component_mm=component,
        solid_component_evolution=component_evolution,
    )
    assert one(n).category == category


@pytest.mark.parametrize(
    ("evolution", "mm", "category"),
    [
        ("baseline", 5, "1"), ("new", 5, "1"), ("baseline", 6, "2"), ("growing", 6, "2"),
        ("new", 29, "2"), ("baseline", 30, "3"), ("new", 30, "3"), ("stable", 30, "2"),
        ("slow_growing", 30, "2"), ("growing", 29, "2"), ("growing", 30, "4B"),
    ],
)  # fmt: skip
def test_ground_glass_nodule(evolution: str, mm: float, category: str) -> None:
    assert one(nodule(mm, "ground_glass", evolution=evolution)).category == category


@pytest.mark.parametrize(
    ("evolution", "mm", "category", "rule"),
    [
        ("stable", 5, "1", RuleId.P9), ("decreasing", 5, "1", RuleId.P9),
        ("growing", 5, "2", RuleId.P9), ("slow_growing", 5, "2", RuleId.P9),
        ("decreasing", 30, "2", RuleId.P11),
    ],
)  # fmt: skip
def test_ground_glass_gaps_wait_for_a_physician(
    evolution: str, mm: float, category: str, rule: RuleId
) -> None:
    result = whole(nodule(mm, "ground_glass", evolution=evolution))
    assert result.category == category
    assert result.awaiting_review == [rule]


def test_slow_growing_small_solid_component_waits_for_a_physician() -> None:
    n = nodule(10, "part_solid", solid_component_mm=3, solid_component_evolution="slow_growing")
    result = whole(n)
    assert (result.category, result.awaiting_review) == (Category.C4A, [RuleId.P10])


# --- measuring (note 2) -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("long_mm", "short_mm", "category", "mean", "differs"),
    [
        (6.4, 5.4, "3", 6, True),  # 6 x 5: 5.5 is 6 or 5
        (6, 6, "3", 6, False),
        (5.4, 5.4, "2", 5, False),
        (6.4, 6.4, "3", 6, False),
        (7.4, 6.4, "3", 7, False),  # 6.5 is 7 or 6: both 3, nothing to ask
        (8, 7, "4A", 8, True),
        (15, 14, "4B", 15, True),
    ],
)  # fmt: skip
def test_a_half_millimetre_takes_the_higher_category(
    long_mm: float, short_mm: float, category: str, mean: float, differs: bool
) -> None:
    result = whole(nodule(size={"long_mm": long_mm, "short_mm": short_mm}))
    (a,) = result.nodules
    assert (result.category, a.mean_diameter_mm) == (category, mean)
    assert (RuleId.P8 in result.awaiting_review) is differs


def test_the_solid_component_is_read_in_whole_millimetres() -> None:
    a = one(nodule(10, "part_solid", solid_component_mm=5.4))
    assert (a.category, a.solid_component_mm) == (Category.C3, 5)
    a = one(nodule(10, "part_solid", solid_component_mm=5.5))
    assert (a.category, a.solid_component_mm) == (Category.C4A, 6)
    assert RuleId.P8 in a.rules


def test_a_missing_solid_component_is_asked_for_when_one_rounding_needs_it() -> None:
    a = one(nodule(5.5, "part_solid"))
    assert a.category is None and a.missing == ["nodule.solid_component_mm"]


def test_volumes_do_not_categorize() -> None:
    a = one(NoduleInput.model_validate({"attenuation": "solid", "volume_mm3": 300}))
    assert a.category is None and a.missing == ["nodule.mean_diameter_mm"]


@pytest.mark.parametrize(("prior", "grown"), [(6, True), (7, False)])
def test_growth_is_two_millimetres_or_more(prior: float, grown: bool) -> None:
    n = nodule(8, prior_size={"long_mm": prior, "short_mm": prior})
    a = one(n, exam_date=TODAY, comparison_date=YEAR_AGO)
    assert a.growth is not None and a.growth.is_growth is grown
    assert a.growth.unit == "mm"


# --- category 1 -------------------------------------------------------------------------------


@pytest.mark.parametrize("evolution", ["baseline", "new", "growing"])
def test_juxtapleural_nodule(evolution: str) -> None:
    assert one(nodule(9, evolution=evolution, **JUXTAPLEURAL)).category == Category.C1
    assert one(nodule(10, evolution=evolution, **JUXTAPLEURAL)).category != Category.C1


@pytest.mark.parametrize("evolution", ["stable", "decreasing", "slow_growing"])
def test_juxtapleural_nodule_at_follow_up_waits_for_a_physician(evolution: str) -> None:
    result = whole(nodule(9, evolution=evolution, **JUXTAPLEURAL))
    assert (result.category, result.awaiting_review) == (Category.C1, [RuleId.P12])


@pytest.mark.parametrize(
    ("change", "reminded"),
    [
        ({"pleural_contact": None}, True),
        ({"pleural_tenting": None}, True),
        ({"pleural_contact": False}, False),  # no contact: solid size criteria
        ({"pleural_tenting": True}, False),
        ({"pleural_contact": None, "margin": "irregular"}, False),
    ],
)
def test_juxtapleural_nodule_without_its_criteria_goes_by_size(
    change: dict[str, Any], reminded: bool
) -> None:
    a = one(nodule(9, **{**JUXTAPLEURAL, **change}))
    assert a.category == Category.C4A
    assert (Notice.JUXTAPLEURAL_UNCONFIRMED in a.notices) is reminded


@pytest.mark.parametrize("flag", ["resolved", "proven_benign"])
def test_resolved_or_proven_benign_is_category_1_without_a_size(flag: str) -> None:
    a = one(nodule(attenuation=None, prior_category="4B", **{flag: True}))
    assert a.category == Category.C1 and a.missing == [] and a.status == "complete"


def test_a_resolved_nodule_leaves_the_exam_to_the_others() -> None:
    assert whole(nodule(attenuation=None, resolved=True), nodule(7)).category == Category.C3


# --- stepped management (note 6) --------------------------------------------------------------


@pytest.mark.parametrize(
    ("prior", "follow_up", "mm", "category"),
    [
        ("3", "fu_6m", 7, "2"),
        ("4A", "fu_3m", 10, "3"),
        ("4B", "fu_3m_instead_of_workup", 16, "4A"),
    ],
)
def test_one_step_at_the_expected_interval(
    prior: str, follow_up: str, mm: float, category: str
) -> None:
    n = nodule(mm, evolution="stable", prior_category=prior)
    result = whole(n, follow_up_type=follow_up)
    assert (result.category, result.awaiting_review) == (category, [])


def test_a_stable_4b_with_no_known_interval_stays_4b_and_asks_for_it() -> None:
    a = one(nodule(16, evolution="stable", prior_category="4B"))
    assert a.category == Category.C4B and Notice.STEP_INTERVAL_UNKNOWN in a.notices


@pytest.mark.parametrize(("prior", "category"), [(None, "4B"), ("4B", "4B")])
def test_a_stable_large_nodule_keeps_4b_without_the_step(prior: str | None, category: str) -> None:
    n = nodule(16, evolution="stable", prior_category=prior)
    result = whole(n, follow_up_type="annual")
    assert (result.category, result.awaiting_review) == (category, [RuleId.P1])


def test_stable_but_across_a_limit_takes_the_size_category() -> None:
    n = nodule(6, evolution="stable", prior_size={"long_mm": 5, "short_mm": 5})
    assert one(n, prior_category="2").category == Category.C3


# --- category 0 (note 12) ---------------------------------------------------------------------


def test_consolidation_suggests_category_0() -> None:
    result = whole(lungs_consolidation="segmental_or_lobar")
    assert result.suggest_0 and result.category == Category.C1
    assert result.suggested_zero_reasons == [ZeroReason.CONSOLIDATION]
    assert result.suggested_recommendation is RecommendationKey.LDCT_1_3M


@pytest.mark.parametrize(
    ("n", "suggested"),
    [
        (nodule(8), True),
        (nodule(7), False),
        (nodule(8, "ground_glass"), False),
        (nodule(8, "part_solid", solid_component_mm=5), False),
    ],
)
def test_infection_suggests_category_0_only_with_a_solid_nodule(
    n: NoduleInput, suggested: bool
) -> None:
    assert whole(n, lungs_other_findings=["infection"]).suggest_0 is suggested


@pytest.mark.parametrize(
    "after",
    [{"prior_category_0": True}, {"prior_category": "0"}],
)
def test_category_0_is_not_suggested_twice(after: dict[str, Any]) -> None:
    result = whole(nodule(9), lungs_consolidation="segmental_or_lobar", **after)
    assert not result.suggest_0
    assert Notice.ZERO_NOT_REPEATED in result.notices


@pytest.mark.parametrize("mm", [3, 7, 20])
def test_a_new_solid_nodule_after_a_category_0_is_category_2(mm: float) -> None:
    n = nodule(mm, evolution="new")
    assert one(n, follow_up_type="fu_1_3m", prior_category_0=True).category == Category.C2


# --- chronic nodular disease, PET/CT, referral ------------------------------------------------


def test_chronic_nodular_disease_changes_the_recommendation_of_category_2_only() -> None:
    result = whole(nodule(5), lungs_chronic_nodular_disease=True)
    assert result.recommendation is RecommendationKey.ANNUAL_LDCT_REFERRAL
    assert result.follow_up is not None and result.follow_up.months_min == 12
    result = whole(nodule(9), lungs_chronic_nodular_disease=True)
    assert (result.category, result.recommendation) == (Category.C4A, RecommendationKey.LDCT_3M)
    assert Notice.CHRONIC_NODULAR_DISEASE in result.notices


@pytest.mark.parametrize(
    ("n", "pet"),
    [
        (nodule(14), False),  # 4A: no PET/CT in v2026
        (nodule(16), True),
        (nodule(20, "part_solid", solid_component_mm=8), True),
        (nodule(31, "ground_glass", evolution="growing"), False),
        (nodule(16, pet_ct_negative=True), False),
    ],
)
def test_pet_ct_is_for_category_4b(n: NoduleInput, pet: bool) -> None:
    assert whole(n).consider_pet_ct is pet


@pytest.mark.parametrize(
    ("nodules", "expected"),
    [
        ([nodule(16)], RecommendationKey.DIAGNOSTIC_WORKUP),
        ([nodule(16, pet_ct_negative=True)], RecommendationKey.MULTIDISCIPLINARY),
        ([nodule(16, pet_ct_negative=True), nodule(17)], RecommendationKey.DIAGNOSTIC_WORKUP),
        (
            [nodule(16, evolution="slow_growing"), nodule(17)],
            RecommendationKey.DIAGNOSTIC_WORKUP_MULTIDISCIPLINARY,
        ),
        (
            [nodule(31, "ground_glass", evolution="growing")],
            RecommendationKey.REFERRAL_MULTIDISCIPLINARY,
        ),
        (
            [
                NoduleInput(
                    lesion="airway", airway_nodule="subsegmental", airway_evolution="growing"
                )
            ],
            RecommendationKey.CLINICAL_REFERRAL,
        ),
    ],
)
def test_recommendation_of_4b(nodules: list[NoduleInput], expected: RecommendationKey) -> None:
    result = whole(*nodules)
    assert (result.category, result.recommendation) == (Category.C4B, expected)


def test_a_growing_large_ground_glass_nodule_still_asks_about_doubling() -> None:
    a = one(nodule(31, "ground_glass", evolution="growing"))
    assert Notice.CONSIDER_4X_GGN_GROWTH in a.notices


# --- airway (note 10) and cysts (note 11) -----------------------------------------------------


@pytest.mark.parametrize(
    ("level", "evolution", "air", "category"),
    [
        ("subsegmental", "baseline", False, "2"),
        ("subsegmental", "new", False, "2"),
        ("subsegmental", "stable", False, "2"),
        ("subsegmental", "growing", False, "4B"),
        ("segmental_or_proximal", "baseline", False, "4A"),
        ("segmental_or_proximal", "new", False, "4A"),
        ("segmental_or_proximal", "stable", False, "4B"),
        ("segmental_or_proximal", "stable", True, None),
    ],
)
def test_airway_nodule(level: str, evolution: str, air: bool, category: str | None) -> None:
    n = NoduleInput.model_validate(
        {
            "lesion": "airway",
            "airway_nodule": level,
            "airway_evolution": evolution,
            "airway_contains_air": air,
        }
    )
    a = one(n, prior_category="4B", follow_up_type="fu_3m")
    assert a.category == category
    assert (a.status is AssessmentStatus.NOT_CATEGORIZED) is (category is None)


@pytest.mark.parametrize(
    ("kind", "change", "component", "component_change", "category"),
    [
        ("thin_walled", "baseline", None, None, None),
        ("thin_walled", "became_multilocular", None, None, "3"),
        ("thick_walled", "baseline", None, None, "4A"),
        ("thick_walled", "growing_cystic_component", None, None, "3"),
        ("thick_walled", "growing_wall", None, None, "4B"),
        ("multilocular", "baseline", None, None, "3"),
        ("multilocular", "baseline", "ground_glass", None, "3"),
        ("multilocular", "baseline", "solid", None, "4B"),
        ("multilocular", "stable", "ground_glass", "new", "4A"),
        ("multilocular", "stable", "solid", "growing", "4B"),
        ("multilocular", "growing_multilocular", None, None, "4A"),
        ("multilocular", "increased_loculation_or_opacity", None, None, "4A"),
        (None, "stable", None, None, None),
    ],
)
def test_cyst(
    kind: str | None,
    change: str,
    component: str | None,
    component_change: str | None,
    category: str | None,
) -> None:
    n = NoduleInput.model_validate(
        {
            "lesion": "cyst",
            "cyst_type": kind,
            "cyst_change": change,
            "cyst_component": component,
            "cyst_component_change": component_change,
        }
    )
    assert one(n).category == category


def test_a_nodule_in_a_unilocular_cyst_is_described_on_its_own() -> None:
    n = NoduleInput(lesion="cyst", cyst_type="thin_walled", cyst_component="solid")
    a = one(n)
    assert a.category is None and Notice.CYST_COMPONENT_SEPARATE in a.notices


# --- the version is the rule set's ------------------------------------------------------------


def test_the_same_nodule_under_each_version() -> None:
    n = nodule(9, evolution="slow_growing")
    assert assess_nodule(n, rules=LUNGRADS_2022).category == Category.C4B
    n = nodule(7, evolution="slow_growing")
    assert assess_nodule(n, rules=LUNGRADS_2022).category == Category.C4B
    assert assess_nodule(n, rules=LUNGRADS_2026).category == Category.C2


def test_an_unknown_version_is_refused() -> None:
    rules = LUNGRADS_2026.model_copy(update={"rules_version": "ACR-LungRADS-v2030"})
    with pytest.raises(LungRadsOntologyError, match="v2030"):
        assess_exam(ExamInput(), rules)


def test_recommendation_of_a_category_the_physician_set() -> None:
    assert recommendation_for(Category.C3, rules=LUNGRADS_2026) is RecommendationKey.LDCT_6M
