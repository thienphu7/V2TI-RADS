"""Conditions of the Lung-RADS rules that no other test took apart, found by mutation testing."""

from datetime import date
from typing import Any

import pytest

from app.domain.lungrads.assess import assess_exam, assess_nodule, uspstf_eligibility
from app.domain.lungrads.models import (
    Category,
    ExamInput,
    NoduleInput,
    Notice,
    RecommendationKey,
    RuleId,
)
from app.domain.lungrads.rules import LUNGRADS_2022, LUNGRADS_2026
from tests.unit.domain.lungrads.test_table_2026 import TODAY, YEAR_AGO, nodule, one, whole

C3, C4A, C4B, C4X = Category.C3, Category.C4A, Category.C4B, Category.C4X
DATED: dict[str, Any] = {"exam_date": TODAY, "comparison_date": YEAR_AGO}
VERSIONS = [pytest.param(LUNGRADS_2022, id="2022"), pytest.param(LUNGRADS_2026, id="2026")]


def lesion(**values: Any) -> NoduleInput:
    return NoduleInput.model_validate(values)


# --- the category the physician said ----------------------------------------------------------
@pytest.mark.parametrize("rules", VERSIONS)
@pytest.mark.parametrize("said", [None, *Category])
def test_a_said_category_is_compared_with_the_computed_one(rules, said) -> None:
    for mm, computed in ((5, Category.C2), (7, C3), (9, C4A), (16, C4B)):
        a = assess_nodule(nodule(mm, physician_category=said), rules=rules)
        assert a.category is computed
        upgrade = said is C4X and computed is not Category.C2
        assert a.category_mismatch == (said not in (None, computed) and not upgrade), (mm, said)
        assert (Notice.CATEGORY_MISMATCH in a.notices) == a.category_mismatch
    unread = assess_nodule(nodule(None, physician_category=said), rules=rules)
    assert not unread.category_mismatch


# --- 4X and S ---------------------------------------------------------------------------------
@pytest.mark.parametrize("rules", VERSIONS)
@pytest.mark.parametrize(
    ("of_nodule", "of_exam", "suggested"),
    [
        ({}, {}, False),
        ({"margin": "spiculated"}, {}, True),
        ({"margin": "irregular"}, {}, False),
        ({}, {"lymph_mediastinal_hilar": "present"}, True),
        ({}, {"lymph_mediastinal_hilar": "absent"}, False),
    ],
)
def test_each_reason_alone_suggests_4x(rules, of_nodule, of_exam, suggested) -> None:
    exam = ExamInput.model_validate(of_exam)
    assert assess_nodule(nodule(9, **of_nodule), exam, rules=rules).suggest_4x is suggested


@pytest.mark.parametrize(
    ("field", "reason", "limit"),
    [
        ("aorta_ascending_diameter_mm", "aorta.ascending_diameter_mm", 42),
        ("pulmonary_artery_diameter_mm", "pulmonary_artery.diameter_mm", 31),
    ],
)
def test_a_vessel_suggests_s_from_its_limit_on(field: str, reason: str, limit: int) -> None:
    for mm, suggested in ((limit - 0.1, False), (limit, True), (limit + 0.1, True)):
        result = assess_exam(ExamInput.model_validate({field: mm}))
        assert (reason in result.s_reasons) is suggested, mm


# --- growth of the solid component --------------------------------------------------------------
@pytest.mark.parametrize("rules", VERSIONS)
@pytest.mark.parametrize(
    ("said", "before", "category"),
    [
        ({}, 3, C4B),  # grew by 3 mm, nothing said: it counts
        ({}, 6, C4A),  # it did not
        ({"evolution": "stable"}, 3, None),  # what was said stands, with a reminder
        ({"solid_component_evolution": "stable"}, 3, None),
    ],
)
def test_measured_growth_of_the_solid_component(rules, said, before, category) -> None:
    size = {"long_mm": 12, "short_mm": 12}
    n = nodule(
        None, "part_solid", size=size, prior_size=size,
        solid_component_mm=6, prior_solid_component_mm=before, **said,
    )  # fmt: skip
    a = assess_nodule(n, ExamInput.model_validate(DATED), rules=rules)
    assert a.solid_growth is not None
    assert a.solid_growth.is_growth is (before == 3)
    assert (a.category is C4B) is (category is C4B)
    reminders = [n for n in a.notices if n is a.solid_growth_notice]
    assert len(reminders) == (1 if said else 0)


def test_two_axes_need_no_reminder_about_one() -> None:
    both = assess_nodule(nodule(None, size={"long_mm": 8, "short_mm": 6}))
    single = assess_nodule(nodule(None, size={"long_mm": 8}))
    assert Notice.MEAN_FROM_SINGLE_AXIS not in both.notices
    assert Notice.MEAN_FROM_SINGLE_AXIS in single.notices


@pytest.mark.parametrize("change", [None, "baseline"])
def test_a_solid_component_said_of_a_solid_nodule_is_pointed_out(change: str | None) -> None:
    for rules in (LUNGRADS_2022, LUNGRADS_2026):
        for kind in ("solid", "part_solid"):
            n = nodule(9, kind, solid_component_mm=3, solid_component_evolution=change)
            notices = assess_nodule(n, rules=rules).notices
            wrong_kind = kind == "solid" and change is not None
            assert (Notice.EVOLUTION_NOT_APPLICABLE in notices) is wrong_kind


# --- v2026 (draft): the repeat CT in place of a workup -------------------------------------------
@pytest.mark.parametrize(
    ("days", "category"), [(90, C4A), (None, C4A), (365, C4B)]
)  # fmt: skip
def test_a_4b_steps_down_only_when_the_dates_agree(days: int | None, category: Category) -> None:
    dates = {} if days is None else {"exam_date": TODAY}
    if days is not None:
        dates["comparison_date"] = date.fromordinal(TODAY.toordinal() - days)
    for prior_of_nodule in (True, False):
        prior = {"prior_category": "4B", "follow_up_type": "fu_3m_instead_of_workup"}
        n = nodule(16, evolution="stable", **(prior if prior_of_nodule else {}))
        result = whole(n, **dates, **({} if prior_of_nodule else prior))
        assert result.category is category


@pytest.mark.parametrize("missing", ["exam_date", "comparison_date"])
def test_a_4b_steps_down_when_a_date_is_not_known(missing: str) -> None:
    n = nodule(16, evolution="stable", prior_category="4B")
    dates = {k: v for k, v in DATED.items() if k != missing}
    assert whole(n, follow_up_type="fu_3m_instead_of_workup", **dates).category is C4A


@pytest.mark.parametrize("prior", [None, "2", "3", "4A"])
def test_a_small_stable_nodule_is_category_2(prior: str | None) -> None:
    a = one(nodule(5, evolution="stable", prior_category=prior, follow_up_type="annual"))
    assert (a.category is Category.C2) == (prior != "4A")
    assert (RuleId.P1 in a.rules) == (prior in ("3", "4A"))


@pytest.mark.parametrize(
    ("evolution", "before", "category"),
    [("stable", 29, "3"), ("stable", 31, "2"), ("decreasing", 31, "2"), ("slow_growing", 29, "2")],
)
def test_a_ground_glass_nodule_that_crossed_30_mm(evolution, before, category) -> None:
    prior = {"long_mm": before, "short_mm": before}
    a = one(nodule(30, "ground_glass", evolution=evolution, prior_size=prior))
    assert a.category == Category(category)


@pytest.mark.parametrize(
    ("change", "part", "category", "rule"),
    [
        (None, None, "4B", "C4B_MULTILOCULAR_SOLID"),
        ("stable", None, "4B", "P4"),
        ("stable", "stable", "4B", "P4"),
        ("stable", "growing", "4B", "C4B_MULTILOCULAR_SOLID"),
        (None, "stable", "4B", "P4"),
        ("growing_wall", "stable", "4B", "P4"),
    ],
)
def test_the_solid_part_of_a_multilocular_cyst(change, part, category, rule) -> None:
    n = lesion(
        lesion="cyst", cyst_type="multilocular", cyst_component="solid",
        cyst_change=change, cyst_component_change=part, prior_category="4B",
    )  # fmt: skip
    a = one(n)
    assert (a.category, RuleId[rule] in a.rules) == (Category(category), True)
    on_schedule = one(n, follow_up_type="fu_3m_instead_of_workup", exam_date=None)
    steps = rule == "P4" and change in (None, "stable")
    assert (on_schedule.category is C4A) is steps


@pytest.mark.parametrize("field", ["calcification", "calcification_pattern"])
@pytest.mark.parametrize("rules", VERSIONS)
def test_either_word_for_benign_calcification_is_enough(rules, field) -> None:
    value: Any = "benign" if field == "calcification" else ("popcorn",)
    assert assess_nodule(nodule(16, **{field: value}), rules=rules).category is Category.C1


@pytest.mark.parametrize(
    ("grown_by", "expected"),
    [
        (0, RecommendationKey.DIAGNOSTIC_WORKUP_MULTIDISCIPLINARY),
        (3, RecommendationKey.DIAGNOSTIC_WORKUP),
        (None, RecommendationKey.DIAGNOSTIC_WORKUP_MULTIDISCIPLINARY),
    ],
)
@pytest.mark.parametrize("kind", ["solid", "part_solid"])
def test_a_slowly_growing_4b_goes_to_the_board_unless_growth_was_measured(
    kind: str, grown_by: int | None, expected: RecommendationKey
) -> None:
    solid_mm = {"solid_component_mm": 9} if kind == "part_solid" else {}
    prior: dict[str, Any] = {}
    if grown_by is not None:
        before = 12 - grown_by if kind == "solid" else 12
        prior["prior_size"] = {"long_mm": before, "short_mm": before}
        if solid_mm:
            prior["prior_solid_component_mm"] = 9 - grown_by
    n = nodule(12, kind, evolution="slow_growing", **solid_mm, **prior)
    assert whole(n, **DATED).recommendation is expected


@pytest.mark.parametrize(
    ("change", "eligible"),
    [
        ({"age": 49}, False),
        ({"age": 50}, True),
        ({"age": 80}, True),
        ({"age": 81}, False),
        ({"pack_years": 19}, False),
        ({"pack_years": 20}, True),
        ({"years_since_quit": 15}, True),
        ({"years_since_quit": 16}, False),
        ({"smoking_status": "current", "years_since_quit": 16}, True),
    ],
)
def test_uspstf_limits_are_inside(change: dict[str, Any], eligible: bool) -> None:
    who = {"age": 60, "smoking_status": "former", "pack_years": 30, "years_since_quit": 5}
    assert uspstf_eligibility(ExamInput.model_validate({**who, **change}))[0] is eligible
