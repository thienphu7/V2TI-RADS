"""Follow-up of a stable lesion: every prior category at every kind of exam, both versions.

The steps the ACR states (3 at 6 months, 4A at 3 months, v2026 also 4B) are written out here. Rows
under P1 / P4 are proposals the physicians have not confirmed: the test holds what the code does.
"""

from datetime import timedelta
from typing import Any

import pytest

from app.domain.lungrads.assess import assess_exam, assess_nodule
from app.domain.lungrads.models import (
    Attenuation,
    Category,
    Comparison,
    CystChange,
    Dims,
    Evolution,
    FollowUpType,
    Juxtapleural,
    Margin,
    NoduleInput,
    Notice,
    RuleId,
    Shape2D,
)
from app.domain.lungrads.rules import LUNGRADS_2022, LUNGRADS_2026
from tests.unit.domain.lungrads.test_assess import (
    C0,
    C2,
    C3,
    C4A,
    C4B,
    EXAM_DATE,
    STABLE,
    THICK,
    cyst,
    exam,
    fired,
    ggn,
    nodule,
    solid,
)

F = FollowUpType
VERSIONS = [pytest.param(LUNGRADS_2022, id="2022"), pytest.param(LUNGRADS_2026, id="2026")]
SOLID_7 = {"mean_diameter_mm": 7.0, "attenuation": Attenuation.SOLID}  # category 3 by size
SOLID_9 = {"mean_diameter_mm": 9.0, "attenuation": Attenuation.SOLID}  # category 4A by size


def mm(diameter: float) -> Dims:
    return Dims(long_mm=diameter, short_mm=diameter)


def stable(values: dict[str, Any], on_exam: bool, **pathway: Any) -> tuple[NoduleInput, dict]:
    """The pathway said for the nodule itself or for the exam: both must read the same."""
    own = {} if on_exam else pathway
    return NoduleInput(evolution=STABLE, **values, **own), pathway if on_exam else {}


@pytest.mark.parametrize("on_exam", [False, True])
@pytest.mark.parametrize("rules", VERSIONS)
@pytest.mark.parametrize(
    ("size", "prior", "kind", "expected"),
    [
        (SOLID_7, C3, F.FU_6M, C2),
        (SOLID_9, C4A, F.FU_3M, C3),
        # P1: another interval than the step's: one below the size, never lower than the step
        (SOLID_7, C3, F.ANNUAL, C2),
        (SOLID_9, C4A, F.FU_6M, C3),
        (SOLID_7, C4A, F.FU_6M, C3),
        (SOLID_7, C2, F.ANNUAL, C2),
    ],
)
def test_a_stable_nodule_steps_down(rules, on_exam, size, prior, kind, expected) -> None:
    n, of_exam = stable(size, on_exam, prior_category=prior, follow_up_type=kind)
    assert assess_exam(exam(n, **of_exam), rules=rules).category is expected


@pytest.mark.parametrize("rules", VERSIONS)
@pytest.mark.parametrize("prior", [C3, C4A])
def test_a_step_at_an_unknown_interval_says_so(rules, prior) -> None:
    said = {}
    for kind in (None, F.FU_6M, F.FU_3M):
        n = NoduleInput(evolution=STABLE, prior_category=prior, follow_up_type=kind, **SOLID_9)
        said[kind] = Notice.STEP_INTERVAL_UNKNOWN in assess_nodule(n, rules=rules).notices
    assert said == {None: True, F.FU_6M: False, F.FU_3M: False}


@pytest.mark.parametrize("kind", [F.FU_1_3M, F.ANNUAL])
def test_only_the_repeat_after_category_0_is_a_first_reading(kind: FollowUpType) -> None:
    after_0 = assess_nodule(solid(9, evolution=STABLE, prior_category=C0, follow_up_type=kind))
    assert after_0.category is (C4A if kind is F.FU_1_3M else C3)
    no_prior = assess_nodule(solid(9, evolution=STABLE, follow_up_type=kind))
    assert no_prior.category is C3


@pytest.mark.parametrize(
    ("prior", "kind", "category", "rule"),
    [
        (C4A, F.FU_3M, C3, RuleId.P4),
        (C3, F.FU_6M, C2, RuleId.N2_STEP_FROM_3),
        (C3, F.ANNUAL, C3, RuleId.P4),
    ],
)
def test_a_stable_cyst(prior, kind, category, rule) -> None:
    lesion = cyst(THICK, CystChange.STABLE, prior_category=prior, follow_up_type=kind)
    result = assess_exam(exam(lesion))
    assert result.category is category
    assert rule in fired(result)


@pytest.mark.parametrize("on_exam", [False, True])
@pytest.mark.parametrize("prior", [None, *Category])
def test_proven_benign_is_the_answer_to_a_4b_or_4x_only(prior, on_exam) -> None:
    n, of_exam = stable(
        {"mean_diameter_mm": 16.0, "attenuation": Attenuation.SOLID, "proven_benign": True},
        on_exam,
        prior_category=prior,
    )
    result = assess_exam(exam(n, **of_exam))
    assert (RuleId.N2_PROVEN_BENIGN in fired(result)) == (prior in (None, C4B, Category.C4X))


def test_a_nodule_that_crossed_a_size_is_not_settled_by_the_old_proof() -> None:
    crossed = solid(16, evolution=STABLE, proven_benign=True, prior_size=mm(14.9))
    assert assess_nodule(crossed).category is C4B


@pytest.mark.parametrize(
    ("evolution", "before", "category"),
    [
        (STABLE, 29.5, C3),  # crossed 30 mm (note 5)
        (STABLE, 30.5, C2),
        (STABLE, None, C2),
        (Evolution.SLOW_GROWING, 29.5, C2),
    ],
)
def test_a_large_ground_glass_nodule_at_follow_up(evolution, before, category) -> None:
    n = ggn(30.5, evolution=evolution, prior_size=before and mm(before))
    assert assess_nodule(n).category is category


@pytest.mark.parametrize("rules", VERSIONS)
@pytest.mark.parametrize("evolution", [Evolution.BASELINE, Evolution.NEW])
def test_the_juxtapleural_row_needs_every_one_of_its_conditions(rules, evolution) -> None:
    whole: dict[str, Any] = {
        "attenuation": Attenuation.SOLID,
        "mean_diameter_mm": 9.0,
        "juxtapleural": Juxtapleural.PERIFISSURAL,
        "margin": Margin.SMOOTH,
        "shape_2d": Shape2D.OVAL,
        "evolution": evolution,
    }
    if rules is LUNGRADS_2026:
        whole |= {"pleural_contact": True, "pleural_tenting": False}
    row = RuleId.N1_JUXTAPLEURAL if rules is LUNGRADS_2026 else RuleId.N2_JUXTAPLEURAL
    assert row in assess_nodule(NoduleInput(**whole), rules=rules).rules
    for change in (
        {"mean_diameter_mm": 10.0},
        {"juxtapleural": None},
        {"margin": Margin.SPICULATED},
        {"margin": None},
        {"shape_2d": None},
        {"attenuation": Attenuation.PART_SOLID, "solid_component_mm": 3.0},
    ):
        assert row not in assess_nodule(NoduleInput(**{**whole, **change}), rules=rules).rules, (
            change
        )


def test_a_cavity_stands_in_for_the_attenuation_only_when_none_was_said() -> None:
    assert RuleId.I02 in assess_nodule(nodule(None, 7, cavitary=True)).rules
    said = assess_nodule(nodule(Attenuation.GROUND_GLASS, 7, cavitary=True))
    assert RuleId.I02 not in said.rules
    assert said.category is C2


@pytest.mark.parametrize("missing", ["exam_date", "comparison_date"])
def test_growth_without_both_dates_is_left_to_the_physician(missing: str) -> None:
    dates = {"exam_date": EXAM_DATE, "comparison_date": EXAM_DATE - timedelta(days=200)}
    e = exam(solid(9, prior_size=mm(7)), comparison=Comparison.AVAILABLE)
    result = assess_exam(e.model_copy(update={**dates, missing: None}))
    growth = result.nodules[0].growth
    assert growth is not None
    assert growth.interval_days is None
    assert growth.is_growth is None


def test_a_volume_is_compared_only_with_a_volume_threshold() -> None:
    small = assess_nodule(nodule(Attenuation.SOLID, volume_mm3=112))
    large = assess_nodule(nodule(Attenuation.SOLID, volume_mm3=113))
    assert (small.category, large.category) == (C2, C3)  # 6 mm = 113 mm3
