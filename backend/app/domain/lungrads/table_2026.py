"""The Lung-RADS v2026 table (ACR, November 2026): measuring, categories, category 0.

Rule ids are those of data/forms/lungrads-2026/ontology.yaml; note numbers are those of v2026.
PROVISIONAL (ADR 0015): P1, P4 and P8-P14 are the team's proposals where the ACR text has a gap,
each marked as awaiting a physician on every result that rests on it.
"""

from collections.abc import Sequence

from app.domain.lungrads.dates import follow_up_kind
from app.domain.lungrads.lesion import (
    COMPONENT_CHANGE,
    MEAN,
    SMALLER_OR_STABLE,
    SOLID_COMPONENT,
    WHOLE_HALF_DOWN,
    WHOLE_HALF_UP,
    Hit,
    LesionState,
    Size,
    Steps,
    Table,
    ZeroCheck,
    crossed,
    new_part_solid,
    part_solid_size,
    stepped,
)
from app.domain.lungrads.models import (
    BENIGN_CALCIFICATION_PATTERNS,
    AirwayNodule,
    Attenuation,
    Calcification,
    Category,
    Comparison,
    Consolidation,
    CystChange,
    CystComponent,
    CystType,
    Evolution,
    ExamInput,
    Fat,
    FollowUpType,
    FullyEvaluable,
    Juxtapleural,
    Lesion,
    Margin,
    NoduleAssessment,
    Notice,
    OtherLungFinding,
    RecommendationKey,
    RuleId,
    Shape2D,
    ZeroReason,
)
from app.domain.lungrads.rules import (
    D4,
    D6,
    D8,
    D10_JUXTAPLEURAL,
    D15,
    D30,
    LungRadsRules,
)

# Question P-2: the ACR text says "nearest whole number" and nothing of a half. Both ways are
# computed and the higher category is shown under P8. Keep one of the two once it is answered.
READINGS = (WHOLE_HALF_UP, WHOLE_HALF_DOWN)

# note 6; the 4B step is for a 3-month CT done instead of the diagnostic workup
STEPS: Steps = {
    Category.C3: (FollowUpType.FU_6M, (Category.C2, RuleId.N2_STEP_FROM_3)),
    Category.C4A: (FollowUpType.FU_3M, (Category.C3, RuleId.N3_STEP_FROM_4A)),
    Category.C4B: (
        FollowUpType.FU_3M_INSTEAD_OF_WORKUP,
        (Category.C4A, RuleId.N4A_STEP_FROM_4B),
    ),
}
_JUXTAPLEURAL = frozenset(
    {Juxtapleural.PERIFISSURAL, Juxtapleural.COSTAL_PLEURA, Juxtapleural.MEDIASTINAL_PLEURA}
)
_JUXTAPLEURAL_SHAPES = frozenset({Shape2D.OVAL, Shape2D.LENTIFORM, Shape2D.TRIANGULAR})
_FIRST_SEEN = frozenset({Evolution.BASELINE, Evolution.NEW})
_LARGER = frozenset({Evolution.GROWING, Evolution.SLOW_GROWING})


# --- solid ------------------------------------------------------------------------------------


def _juxtapleural(x: LesionState) -> Category | None:
    """Category 1 of a juxtapleural nodule < 10 mm that meets every criterion.

    Touching the pleura without tenting is part of them: when one was not said, the nodule goes by
    its size and the physician is reminded.
    """
    n = x.n
    if (
        n.juxtapleural not in _JUXTAPLEURAL
        or n.margin is not Margin.SMOOTH
        or n.shape_2d not in _JUXTAPLEURAL_SHAPES
        or x.ge(x.d, D10_JUXTAPLEURAL)
        or n.pleural_contact is False
        or n.pleural_tenting is True
    ):
        return None
    if n.pleural_contact is None or n.pleural_tenting is None:
        x.notices.append(Notice.JUXTAPLEURAL_UNCONFIRMED)
        return None
    if x.evolution in (Evolution.BASELINE, Evolution.NEW, Evolution.GROWING):
        return x.take((Category.C1, RuleId.N1_JUXTAPLEURAL))
    return x.take((Category.C1, RuleId.P12))


def _solid_size(x: LesionState, d: Size) -> Hit:
    if not x.ge(d, D6):
        return Category.C2, RuleId.N2_SOLID_BASELINE
    if not x.ge(d, D8):
        return Category.C3, RuleId.N3_SOLID_BASELINE
    if not x.ge(d, D15):
        return Category.C4A, RuleId.N4A_SOLID_BASELINE
    return Category.C4B, RuleId.N4B_SOLID_BASELINE


def _solid(x: LesionState) -> Category | None:
    d = x.d
    if not x.need(d, MEAN):
        return None
    if (benign := _juxtapleural(x)) is not None:
        return benign
    evo = x.evolution
    large = x.ge(d, D8)
    if evo is Evolution.BASELINE:
        return x.take(_solid_size(x, d))
    if evo is Evolution.NEW:
        return x.take(_new_solid(x, d))
    if evo is Evolution.GROWING:
        if large:
            return x.take((Category.C4B, RuleId.N4B_SOLID_NEW_GROWING))
        return x.take((Category.C4A, RuleId.N4A_SOLID_GROWING))
    if evo is Evolution.SLOW_GROWING:
        if large:
            return x.take((Category.C4B, RuleId.N4B_SOLID_SLOW))
        return x.take((Category.C2, RuleId.N2_SOLID_SLOW))
    prior = _solid_size(x, x.prior_d) if x.prior_d.known else None
    return _stable(x, _solid_size(x, d), prior)


def _new_solid(x: LesionState, d: Size) -> Hit:
    kind = x.n.follow_up_type or x.exam.follow_up_type
    if kind is FollowUpType.FU_1_3M and _after_zero(x.exam, x.n.prior_category):
        # note 12: at the 1-3 month CT after a category 0, whatever the size
        return Category.C2, RuleId.N2_NEW_AFTER_0
    if not x.ge(d, D4):
        return Category.C2, RuleId.N2_SOLID_NEW
    if not x.ge(d, D6):
        return Category.C3, RuleId.N3_SOLID_NEW
    if not x.ge(d, D8):
        return Category.C4A, RuleId.N4A_SOLID_NEW
    return Category.C4B, RuleId.N4B_SOLID_NEW_GROWING


def _stable(x: LesionState, size: Hit, prior_size: Hit | None) -> Category:
    """Stable or smaller: < 6 mm is a row of the table, unless a prior 3-4B steps down."""
    prior = x.n.prior_category or x.exam.prior_category
    if (size[0] is Category.C2 and prior not in STEPS) or crossed(x, size, prior_size):
        return x.take(size)
    return _step(x, size, RuleId.P1)


def _step(x: LesionState, size: Hit, proposal: RuleId) -> Category:
    """Keep 4B unless this is the specified repeat CT in place of diagnostic evaluation."""
    prior = x.n.prior_category or x.exam.prior_category
    kind = x.n.follow_up_type or x.exam.follow_up_type
    on_schedule = kind is FollowUpType.FU_3M_INSTEAD_OF_WORKUP
    if on_schedule and x.exam.exam_date is not None and x.exam.comparison_date is not None:
        days = (x.exam.exam_date - x.exam.comparison_date).days
        on_schedule = follow_up_kind(days) is FollowUpType.FU_3M
    if prior is Category.C4B and not on_schedule:
        notice = Notice.STEP_INTERVAL_UNKNOWN if kind is None else Notice.STEP_OTHER_INTERVAL
        x.notices.append(notice)
        return x.take((Category.C4B, proposal))
    return stepped(x, size, proposal, STEPS)


# --- part-solid and ground-glass --------------------------------------------------------------


def _part_solid(x: LesionState) -> Category | None:
    d, s = x.d, x.s
    if not x.need(d, MEAN):
        return None
    evo = x.evolution
    if evo is Evolution.NEW:
        return new_part_solid(x)
    changed = evo is Evolution.GROWING or x.solid_evolution in COMPONENT_CHANGE
    if changed or Evolution.SLOW_GROWING in (evo, x.solid_evolution):
        # physician to confirm, as in v2022: a nodule said to grow as a whole is categorized by
        # its solid component as if that grew
        if not x.need(s, SOLID_COMPONENT):
            return None
        if x.ge(s, D4):
            row = RuleId.N4B_PART_SOLID_NEW_COMPONENT if changed else RuleId.N4B_PART_SOLID_SLOW
            return x.take((Category.C4B, row))
        row = RuleId.N4A_PART_SOLID_NEW_COMPONENT if changed else RuleId.P10
        return x.take((Category.C4A, row))
    size = part_solid_size(x, d, s)
    if size is None:
        x.need(s, SOLID_COMPONENT)
        return None
    if evo is Evolution.BASELINE:
        return x.take(size)
    prior = part_solid_size(x, x.prior_d, x.prior_s) if x.prior_d.known else None
    return _stable(x, size, prior)


def _ground_glass(x: LesionState) -> Category | None:
    d, evo = x.d, x.evolution
    if not x.need(d, MEAN):
        return None
    if not x.ge(d, D6):
        if evo in _FIRST_SEEN:
            return x.take((Category.C1, RuleId.N1_GGN_SMALL))
        return x.take((Category.C2 if evo in _LARGER else Category.C1, RuleId.P9))
    if not x.ge(d, D30):
        return x.take((Category.C2, RuleId.N2_GGN_MEDIUM))
    if evo is Evolution.GROWING:
        x.notices.append(Notice.CONSIDER_4X_GGN_GROWTH)
        return x.take((Category.C4B, RuleId.N4B_GGN_GROWING))
    crossed_30 = x.prior_d.known and not x.ge(x.prior_d, D30)
    if evo in _FIRST_SEEN or (evo in SMALLER_OR_STABLE and crossed_30):
        return x.take((Category.C3, RuleId.N3_GGN_LARGE))
    if evo is Evolution.DECREASING:
        return x.take((Category.C2, RuleId.P11))
    return x.take((Category.C2, RuleId.N2_GGN_LARGE_STABLE))


# --- airway and cyst --------------------------------------------------------------------------


def _airway(x: LesionState) -> Category | None:
    n, evo = x.n, x.evolution
    if n.airway_nodule is None:
        x.missing.append("airway.nodule")
        return None
    if n.airway_nodule is AirwayNodule.NONE:
        x.not_categorized = True
        return None
    if n.airway_nodule is AirwayNodule.SEGMENTAL_OR_PROXIMAL:
        if n.airway_contains_air:
            _unclassified(x, RuleId.U_AIRWAY_AIR)
            return None
        if evo in _FIRST_SEEN:
            return x.take((Category.C4A, RuleId.A4A_SEGMENTAL))
        return x.take((Category.C4B, RuleId.A4B_PERSISTENT))  # persists: no step down (note 10)
    if evo is Evolution.GROWING:
        return x.take((Category.C4B, RuleId.A4B_SUBSEGMENTAL_GROWING))
    if evo is Evolution.SLOW_GROWING:
        return x.take((Category.C4B, RuleId.P14))
    return x.take((Category.C2, RuleId.A2_SUBSEGMENTAL))


def _unclassified(x: LesionState, rule: RuleId) -> None:
    """A finding the ACR leaves without a category."""
    x.not_categorized = True
    x.fired.append(rule)


def _cyst(x: LesionState) -> Category | None:
    n = x.n
    kind, change = n.cyst_type, n.cyst_change or CystChange.BASELINE
    if n.cyst_component not in (None, CystComponent.NONE):
        if kind is CystType.MULTILOCULAR:
            category = _multilocular_component(x, change)
            if category is not None:
                return category
        else:
            x.notices.append(Notice.CYST_COMPONENT_SEPARATE)
    if change is CystChange.GROWING_WALL:
        return x.take((Category.C4B, RuleId.C4B_GROWING_WALL))
    if change is CystChange.GROWING_MULTILOCULAR or (
        kind is CystType.MULTILOCULAR and change is CystChange.GROWING_CYSTIC_COMPONENT
    ):
        return x.take((Category.C4A, RuleId.C4A_GROWING_MULTILOCULAR))
    if change is CystChange.INCREASED_LOCULATION_OR_OPACITY:
        return x.take((Category.C4A, RuleId.P13))
    if change is CystChange.BECAME_MULTILOCULAR:
        return x.take((Category.C3, RuleId.C3_BECAME_MULTILOCULAR))
    if kind is None:
        x.missing.append("cyst.type")
        return None
    if kind is CystType.THIN_WALLED:
        _unclassified(x, RuleId.U_CYST_THIN_WALLED)
        return None
    if change is CystChange.GROWING_CYSTIC_COMPONENT:
        return x.take((Category.C3, RuleId.C3_GROWING_CYSTIC))
    if kind is CystType.MULTILOCULAR:
        size: Hit = (Category.C3, RuleId.C3_MULTILOCULAR)
    else:
        size = (Category.C4A, RuleId.C4A_THICK_WALLED)
    if change is CystChange.STABLE:
        return _step(x, size, RuleId.P4)
    return x.take(size)


def _multilocular_component(x: LesionState, change: CystChange) -> Category | None:
    """Rows of the solid or ground-glass part; None leaves the cyst to its own change."""
    solid = x.n.cyst_component is CystComponent.SOLID
    part = x.n.cyst_component_change
    if not solid:
        if part in (Evolution.NEW, *_LARGER):
            return x.take((Category.C4A, RuleId.C4A_MULTILOCULAR_GROUND_GLASS))
        return None
    size: Hit = (Category.C4B, RuleId.C4B_MULTILOCULAR_SOLID)
    unchanged = part in SMALLER_OR_STABLE or (part is None and change is CystChange.STABLE)
    if not unchanged:
        return x.take(size)
    if change in (CystChange.STABLE, CystChange.BASELINE):
        return _step(x, size, RuleId.P4)
    return x.take((Category.C4B, RuleId.P4))  # the cyst itself changed: no step down


# --- lesion -----------------------------------------------------------------------------------


def categorize(x: LesionState) -> Category | None:
    """Category of one lesion by the v2026 table."""
    n = x.n
    if n.resolved:
        return x.take((Category.C1, RuleId.N1_RESOLVED))
    if n.proven_benign:
        return x.take((Category.C1, RuleId.N1_PROVEN_BENIGN))
    if n.lesion is Lesion.AIRWAY:
        return _airway(x)
    if n.lesion is Lesion.CYST:
        return _cyst(x)
    benign_pattern = any(p in BENIGN_CALCIFICATION_PATTERNS for p in n.calcification_pattern)
    if n.calcification is Calcification.BENIGN or benign_pattern:
        return x.take((Category.C1, RuleId.N1_CALC))
    if n.fat is Fat.PRESENT:
        return x.take((Category.C1, RuleId.N1_FAT))
    x.attenuation = n.attenuation
    if n.attenuation is None and n.cavitary:
        x.fired.append(RuleId.I02)  # note 11: a cavitary nodule is managed as solid
        x.attenuation = Attenuation.SOLID
    if n.solid_component_evolution is not None and x.attenuation is not Attenuation.PART_SOLID:
        x.notices.append(Notice.EVOLUTION_NOT_APPLICABLE)
    if x.attenuation is Attenuation.SOLID:
        return _solid(x)
    if x.attenuation is Attenuation.PART_SOLID:
        return _part_solid(x)
    if x.attenuation is Attenuation.GROUND_GLASS:
        return _ground_glass(x)
    x.missing.append("nodule.attenuation")
    return None


# --- exam -------------------------------------------------------------------------------------


def _after_zero(exam: ExamInput, lesion_prior: Category | None = None) -> bool:
    """Actual evidence of a prior category 0, independent of the time between exams."""
    if exam.prior_category_0 is not None:
        return exam.prior_category_0
    if exam.prior_category is not None:
        return exam.prior_category is Category.C0
    return lesion_prior is Category.C0 or any(n.prior_category is Category.C0 for n in exam.nodules)


def _large_solid(
    exam: ExamInput, nodules: Sequence[NoduleAssessment], rules: LungRadsRules
) -> bool:
    limit = rules.threshold(D8).mm
    return any(
        n.lesion is Lesion.NODULE
        and n.attenuation is Attenuation.SOLID
        and a.mean_diameter_mm is not None
        and a.mean_diameter_mm >= limit
        for n, a in zip(exam.nodules, nodules, strict=True)
    )


def zero(exam: ExamInput, nodules: Sequence[NoduleAssessment], rules: LungRadsRules) -> ZeroCheck:
    """Category 0. Findings of infection or inflammation only suggest it (note 12).

    They do so for a segmental or lobar consolidation or a solid nodule >= 8 mm, and never on
    the exam after a category 0.
    """
    sets: list[ZeroReason] = []
    if exam.comparison is Comparison.PENDING:
        sets.append(ZeroReason.COMPARISON_PENDING)
    if exam.lungs_fully_evaluable is FullyEvaluable.NO:
        sets.append(ZeroReason.NOT_FULLY_EVALUABLE)
    suggests: list[ZeroReason] = []
    if exam.lungs_consolidation is Consolidation.SEGMENTAL_OR_LOBAR:
        suggests.append(ZeroReason.CONSOLIDATION)
    if OtherLungFinding.INFECTION in exam.lungs_other_findings and _large_solid(
        exam, nodules, rules
    ):
        suggests.append(ZeroReason.INFECTION)
    if suggests and _after_zero(exam):
        return ZeroCheck(sets, [], [Notice.ZERO_NOT_REPEATED])
    return ZeroCheck(sets, suggests, [])


_AIRWAY_4B = frozenset({RuleId.A4B_PERSISTENT, RuleId.A4B_SUBSEGMENTAL_GROWING, RuleId.P14})


def _slow_growing_4b(nodule: NoduleAssessment) -> bool:
    """A slow-growth rule without measurements meeting the single-interval growth threshold."""
    if RuleId.N4B_SOLID_SLOW in nodule.rules:
        return nodule.growth is None or not nodule.growth.is_growth
    if RuleId.N4B_PART_SOLID_SLOW in nodule.rules:
        return nodule.solid_growth is None or not nodule.solid_growth.is_growth
    return False


def recommend(
    category: Category,
    nodules: Sequence[NoduleAssessment],
    exam: ExamInput,
    rules: LungRadsRules,
) -> RecommendationKey:
    """Recommendation of a non-zero category; at 4B it depends on what made it 4B."""
    if category is Category.C2 and exam.lungs_chronic_nodular_disease:
        return RecommendationKey.ANNUAL_LDCT_REFERRAL
    if category is not Category.C4B:
        return rules.recommendations[category]
    at_4b = [i for i, a in enumerate(nodules) if a.category is Category.C4B]
    if not at_4b:
        return rules.recommendations[category]
    if all(_AIRWAY_4B.intersection(nodules[i].rules) for i in at_4b):
        return RecommendationKey.CLINICAL_REFERRAL
    if all(RuleId.N4B_GGN_GROWING in nodules[i].rules for i in at_4b):
        return RecommendationKey.REFERRAL_MULTIDISCIPLINARY
    if exam.nodules and all(exam.nodules[i].pet_ct_negative for i in at_4b):
        return RecommendationKey.MULTIDISCIPLINARY
    if any(_slow_growing_4b(nodules[i]) for i in at_4b):
        return RecommendationKey.DIAGNOSTIC_WORKUP_MULTIDISCIPLINARY
    return rules.recommendations[category]


TABLE_2026 = Table(
    readings=READINGS,
    categorize=categorize,
    zero=zero,
    recommend=recommend,
    pet_ct=frozenset({Category.C4B, Category.C4X}),
    proposed=frozenset(
        {
            RuleId.P1,
            RuleId.P4,
            RuleId.P8,
            RuleId.P9,
            RuleId.P10,
            RuleId.P11,
            RuleId.P12,
            RuleId.P13,
            RuleId.P14,
        }
    ),
)
