"""Lung-RADS over whole ranges: v2022 against the published size table, and both versions against
statements that hold for any exam.
"""

from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.lungrads.assess import assess_exam, assess_nodule, growth_check
from app.domain.lungrads.models import (
    AirwayNodule,
    AssessmentStatus,
    Attenuation,
    Calcification,
    Category,
    Comparison,
    CystChange,
    CystComponent,
    CystType,
    Dims,
    Evolution,
    ExamInput,
    Fat,
    FollowUpType,
    FullyEvaluable,
    Juxtapleural,
    Lesion,
    LymphNodes,
    Margin,
    NoduleInput,
    OtherLungFinding,
    Shape2D,
    SuspiciousFeature,
)
from app.domain.lungrads.rules import LUNGRADS_2022, LUNGRADS_2026
from tests.unit.domain.properties import RULES

# --- Lung-RADS v2022: the published size table ------------------------------------------------
# ACR Lung-RADS v2022, November 2022. (first size of the row, category), mean diameter in mm.
C1, C2, C3, C4A, C4B = Category.C1, Category.C2, Category.C3, Category.C4A, Category.C4B
SOLID, PART, GGN = Attenuation.SOLID, Attenuation.PART_SOLID, Attenuation.GROUND_GLASS
BASE, NEW, GROW = Evolution.BASELINE, Evolution.NEW, Evolution.GROWING
TABLE = {
    (SOLID, BASE): [(0, C2), (6, C3), (8, C4A), (15, C4B)],
    (SOLID, NEW): [(0, C2), (4, C3), (6, C4A), (8, C4B)],
    (SOLID, GROW): [(0, C4A), (8, C4B)],
    (GGN, BASE): [(0, C2), (30, C3)],
    (GGN, NEW): [(0, C2), (30, C3)],
}
TENTHS = [n / 10 for n in range(10, 401)]


def row(rows: list[tuple[int, Category]], mm: float) -> Category:
    return [c for start, c in rows if mm >= start][-1]


@pytest.mark.parametrize(("kind", "evolution"), TABLE)
def test_every_tenth_of_a_millimetre_is_in_its_row(kind: Attenuation, evolution: Evolution) -> None:
    for mm in TENTHS:
        n = NoduleInput(attenuation=kind, evolution=evolution, mean_diameter_mm=mm)
        assert assess_nodule(n).category is row(TABLE[kind, evolution], mm), mm


@pytest.mark.parametrize("mm", [5.9, 6.0, 12.0, 30.0])
def test_part_solid_nodules_go_by_their_solid_component(mm: float) -> None:
    for tenth in range(10, int(mm * 10) + 1):
        solid = tenth / 10
        part = {"attenuation": PART, "mean_diameter_mm": mm, "solid_component_mm": solid}
        base = assess_nodule(NoduleInput(evolution=BASE, **part)).category
        assert base is (C2 if mm < 6 else row([(0, C3), (6, C4A), (8, C4B)], solid)), solid
        grown = assess_nodule(NoduleInput(evolution=GROW, **part)).category
        assert grown is row([(0, C4A), (4, C4B)], solid), solid


DAY = date(2026, 12, 8)


@given(
    prior=st.integers(10, 300),
    change=st.integers(-50, 60),
    days=st.integers(1, 900),
)
@RULES
def test_growth_is_more_than_a_millimetre_and_a_half_within_a_year(
    prior: int, change: int, days: int
) -> None:
    before = DAY - timedelta(days=days)
    current = max(1, prior + change)
    g = growth_check(current / 10, prior / 10, DAY, before, LUNGRADS_2022)
    assert g.exceeds_threshold == (current - prior > 15)
    assert g.is_growth == (current - prior > 15 and before >= date(2025, 12, 8))


# --- both versions: what holds for any exam -----------------------------------------------------
def some(kind) -> st.SearchStrategy:
    return st.none() | st.sampled_from(list(kind))


MM = st.integers(10, 400).map(lambda n: n / 10)
DIMS = st.builds(lambda a, b: Dims(long_mm=max(a, b), short_mm=min(a, b)), MM, MM)
STATED = some([C1, C2, C3, C4A, C4B])
NODULES = st.builds(
    NoduleInput,
    lesion=st.sampled_from([Lesion.NODULE] * 4 + [Lesion.AIRWAY, Lesion.CYST]),
    attenuation=some(Attenuation),
    size=st.none() | DIMS,
    mean_diameter_mm=st.none() | MM,
    solid_component_mm=st.none() | MM,
    solid_component_evolution=some(Evolution),
    shape_2d=some(Shape2D),
    margin=some(Margin),
    fat=some(Fat),
    calcification=some(Calcification),
    evolution=some(Evolution),
    prior_size=st.none() | DIMS,
    prior_solid_component_mm=st.none() | MM,
    prior_category=STATED,
    follow_up_type=some(FollowUpType),
    juxtapleural=some(Juxtapleural),
    suspicious_features=st.lists(st.sampled_from(list(SuspiciousFeature)), max_size=1).map(tuple),
    proven_benign=st.booleans(),
    pleural_contact=st.none() | st.booleans(),
    pleural_tenting=st.none() | st.booleans(),
    pet_ct_negative=st.booleans(),
    resolved=st.booleans(),
    airway_nodule=some(AirwayNodule),
    airway_evolution=some(Evolution),
    airway_contains_air=st.booleans(),
    cyst_type=some(CystType),
    cyst_change=some(CystChange),
    cyst_component=some(CystComponent),
    cyst_component_change=some(Evolution),
)
EXAMS = st.builds(
    ExamInput,
    exam_date=st.just(DAY),
    comparison=some(Comparison),
    comparison_date=st.none() | st.integers(20, 900).map(lambda d: DAY - timedelta(days=d)),
    prior_category=STATED,
    follow_up_type=some(FollowUpType),
    lungs_fully_evaluable=some(FullyEvaluable),
    lungs_other_findings=st.lists(st.sampled_from(list(OtherLungFinding)), max_size=2).map(tuple),
    lymph_mediastinal_hilar=some(LymphNodes),
    nodules=st.lists(NODULES, max_size=4).map(tuple),
)
VERSIONS = pytest.mark.parametrize("rules", [LUNGRADS_2022, LUNGRADS_2026], ids=["2022", "2026"])


@VERSIONS
@given(exam=EXAMS)
@RULES
def test_the_exam_takes_the_highest_category_of_its_lesions(rules, exam: ExamInput) -> None:
    a = assess_exam(exam, rules)
    given_ = [n.category for n in a.nodules if n.category is not None]
    if given_:
        assert a.nodule_category is max(given_, key=rules.rank)
    assert a.category in (Category.C0, a.nodule_category)
    assert (a.category is Category.C0) == bool(a.zero_reasons)
    assert (a.category is None) == (a.recommendation is None)


@VERSIONS
@given(exam=EXAMS)
@RULES
def test_a_category_is_explained_and_a_missing_one_says_what_is_missing(
    rules, exam: ExamInput
) -> None:
    for n in assess_exam(exam, rules).nodules:
        if n.category is None:
            assert n.status in (AssessmentStatus.INSUFFICIENT, AssessmentStatus.NOT_CATEGORIZED)
            assert n.missing or n.status is AssessmentStatus.NOT_CATEGORIZED
        else:
            assert n.rules
            assert n.status in (AssessmentStatus.COMPLETE, AssessmentStatus.PROVISIONAL)
        # 4X is only ever suggested, on the categories that allow it
        assert n.category is not Category.C4X
        assert not n.suggest_4x or n.category in rules.four_x_eligible


@VERSIONS
@given(exam=EXAMS, data=st.data())
@RULES
def test_the_order_of_the_lesions_does_not_matter(rules, exam: ExamInput, data) -> None:
    shuffled = exam.model_copy(update={"nodules": tuple(data.draw(st.permutations(exam.nodules)))})
    a, b = assess_exam(exam, rules), assess_exam(shuffled, rules)
    assert (a.category, a.recommendation, a.suggest_4x, a.follow_up) == (
        b.category, b.recommendation, b.suggest_4x, b.follow_up,
    )  # fmt: skip


@VERSIONS
@given(exam=EXAMS, more=NODULES)
@RULES
def test_one_more_lesion_never_lowers_the_exam(rules, exam: ExamInput, more: NoduleInput) -> None:
    a = assess_exam(exam, rules)
    b = assess_exam(exam.model_copy(update={"nodules": (*exam.nodules, more)}), rules)
    if a.nodule_category is not None and b.nodule_category is not None:
        assert rules.rank(b.nodule_category) >= rules.rank(a.nodule_category)


@VERSIONS
@given(
    n=NODULES.filter(lambda n: n.lesion is Lesion.NODULE and n.prior_size is None),
    sizes=st.tuples(MM, MM).map(sorted),
)
@RULES
def test_a_larger_nodule_never_gets_a_lower_category(rules, n: NoduleInput, sizes) -> None:
    """With everything else the same, and no measured growth that could change its evolution."""
    small, large = (
        assess_nodule(
            n.model_copy(update={"size": None, "mean_diameter_mm": mm}), rules=rules
        ).category
        for mm in sizes
    )
    if small is not None and large is not None:
        assert rules.rank(large) >= rules.rank(small)
