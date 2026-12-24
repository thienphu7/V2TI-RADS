"""The Lung-RADS v2022 table (ACR, November 2022): measuring, categories, category 0.

Rule ids are those of data/forms/lungrads-2022/ontology.yaml: N* nodule rows, A* airway rows,
C* cyst rows; plus inference I02 and P1-P5, engine rules the ACR table has no row for, awaiting
physician review (docs/forms/lungrads/doi-chieu-ontology-pr90.md §3).
"""

from collections.abc import Sequence

from app.domain.lungrads.lesion import (
    COMPONENT_CHANGE,
    MEAN,
    SMALLER_OR_STABLE,
    SOLID_COMPONENT,
    TENTH,
    Hit,
    LesionState,
    Size,
    Steps,
    Table,
    ZeroCheck,
    crossed,
    follow_up,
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
    CystChange,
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

_JUXTAPLEURAL = frozenset(
    {Juxtapleural.PERIFISSURAL, Juxtapleural.COSTAL_PLEURA, Juxtapleural.MEDIASTINAL_PLEURA}
)
_JUXTAPLEURAL_SHAPES = frozenset({Shape2D.OVAL, Shape2D.LENTIFORM, Shape2D.TRIANGULAR})
STEPS: Steps = {
    Category.C3: (FollowUpType.FU_6M, (Category.C2, RuleId.N2_STEP_FROM_3)),
    Category.C4A: (FollowUpType.FU_3M, (Category.C3, RuleId.N3_STEP_FROM_4A)),
}


# --- size tables (baseline rows); also used for a size-range crossing and for P1 -------------


def _solid_size(x: LesionState, d: Size) -> Hit:
    if _juxtapleural_benign(x, d):
        return Category.C2, RuleId.N2_JUXTAPLEURAL
    if not x.ge(d, D6):
        return Category.C2, RuleId.N2_SOLID_BASELINE
    if not x.ge(d, D8):
        return Category.C3, RuleId.N3_SOLID_BASELINE
    if not x.ge(d, D15):
        return Category.C4A, RuleId.N4A_SOLID_BASELINE
    return Category.C4B, RuleId.N4B_SOLID_BASELINE


def _ground_glass_size(x: LesionState, d: Size) -> Hit:
    if not x.ge(d, D30):
        return Category.C2, RuleId.N2_GGN_SMALL
    return Category.C3, RuleId.N3_GGN_LARGE


def _juxtapleural_benign(x: LesionState, d: Size) -> bool:
    """N2-JUXTAPLEURAL: juxtapleural, solid, smooth, oval/lentiform/triangular, mean < 10 mm."""
    n = x.n
    return (
        n.juxtapleural in _JUXTAPLEURAL
        and x.attenuation is Attenuation.SOLID
        and n.margin is Margin.SMOOTH
        and n.shape_2d in _JUXTAPLEURAL_SHAPES
        and not x.ge(d, D10_JUXTAPLEURAL)
    )


def _prior_size(x: LesionState, attenuation: Attenuation) -> Hit | None:
    if not x.prior_d.known:
        return None
    if attenuation is Attenuation.SOLID:
        return _solid_size(x, x.prior_d)
    if attenuation is Attenuation.PART_SOLID:
        return part_solid_size(x, x.prior_d, x.prior_s)
    return _ground_glass_size(x, x.prior_d)


def _proven_benign(x: LesionState) -> Category | None:
    prior = x.n.prior_category or x.exam.prior_category
    if x.n.proven_benign and prior in (None, Category.C4B, Category.C4X):
        return x.take((Category.C2, RuleId.N2_PROVEN_BENIGN))
    return None


def _follow_up(x: LesionState, size: Hit, prior_size: Hit | None) -> Category:
    if not crossed(x, size, prior_size) and (benign := _proven_benign(x)):
        return benign
    return follow_up(x, size, prior_size, STEPS)


# --- per attenuation and lesion ---------------------------------------------------------------


def _solid(x: LesionState, d: Size) -> Category | None:
    if not x.need(d, MEAN):
        return None
    evo = x.evolution
    if evo is Evolution.BASELINE:
        return x.take(_solid_size(x, d))
    if evo is Evolution.NEW:
        if _juxtapleural_benign(x, d):
            return x.take((Category.C2, RuleId.N2_JUXTAPLEURAL))
        if not x.ge(d, D4):
            return x.take((Category.C2, RuleId.N2_SOLID_NEW))
        if not x.ge(d, D6):
            return x.take((Category.C3, RuleId.N3_SOLID_NEW))
        if not x.ge(d, D8):
            return x.take((Category.C4A, RuleId.N4A_SOLID_NEW))
        return x.take((Category.C4B, RuleId.N4B_SOLID_NEW_GROWING))
    if evo is Evolution.GROWING:
        if not x.ge(d, D8):
            return x.take((Category.C4A, RuleId.N4A_SOLID_GROWING))
        return x.take((Category.C4B, RuleId.N4B_SOLID_NEW_GROWING))
    if evo is Evolution.SLOW_GROWING:
        return x.take((Category.C4B, RuleId.N4B_SLOW_GROWING))
    return _follow_up(x, _solid_size(x, d), _prior_size(x, Attenuation.SOLID))


def _part_solid(x: LesionState) -> Category | None:
    d, s = x.d, x.s
    if not x.need(d, MEAN):
        return None
    evo = x.evolution
    if evo is Evolution.SLOW_GROWING:
        return x.take((Category.C4B, RuleId.N4B_SLOW_GROWING))
    if evo is Evolution.NEW:
        return new_part_solid(x)
    if evo is Evolution.GROWING or x.solid_evolution in COMPONENT_CHANGE:
        # physician to confirm: a growing part-solid nodule is categorized by its solid
        # component as a new or growing one (the rows read nodule.solid_component_evolution)
        if not x.need(s, SOLID_COMPONENT):
            return None
        if x.ge(s, D4):
            return x.take((Category.C4B, RuleId.N4B_PART_SOLID_NEW_COMPONENT))
        return x.take((Category.C4A, RuleId.N4A_PART_SOLID_NEW_COMPONENT))
    size = part_solid_size(x, d, s)
    if size is None:
        x.need(s, SOLID_COMPONENT)
        return None
    if evo is Evolution.BASELINE:
        return x.take(size)
    return _follow_up(x, size, _prior_size(x, Attenuation.PART_SOLID))


def _ground_glass(x: LesionState) -> Category | None:
    d = x.d
    if not x.need(d, MEAN):
        return None
    size = _ground_glass_size(x, d)
    if size[0] is Category.C2:
        return x.take(size)  # N2-GGN-SMALL: < 30 mm whatever the evolution
    evo = x.evolution
    if evo in (Evolution.BASELINE, Evolution.NEW):
        return x.take(size)  # N3-GGN-LARGE
    if evo is Evolution.GROWING:
        # P2, physician to confirm: the ACR gives no row; 3, consider 4X if doubled in a year
        x.notices.append(Notice.CONSIDER_4X_GGN_GROWTH)
        return x.take((Category.C3, RuleId.P2))
    prior_size = _prior_size(x, Attenuation.GROUND_GLASS)
    if evo in SMALLER_OR_STABLE and prior_size is not None and prior_size[0] is Category.C2:
        return x.take(size)  # crossed 30 mm (note 5)
    # stable, decreasing or slowly growing >= 30 mm
    return x.take((Category.C2, RuleId.N2_GGN_LARGE_STABLE))


def _airway(x: LesionState) -> Category | None:
    n = x.n
    if n.airway_nodule is None:
        x.missing.append("airway.nodule")
        return None
    if n.airway_nodule is AirwayNodule.NONE:
        x.not_categorized = True
        return None
    first_seen = x.evolution in (Evolution.BASELINE, Evolution.NEW)
    if n.airway_nodule is AirwayNodule.SEGMENTAL_OR_PROXIMAL:
        if n.airway_contains_air:
            # note 11c: air in a segmental or more proximal airway abnormality favours
            # secretions; it is not a 4A / 4B airway nodule (`unless` of those rows)
            return x.take((Category.C2, RuleId.A2_AIR_CONTENT))
        if first_seen:
            return x.take((Category.C4A, RuleId.A4A_SEGMENTAL))
        # persistent at follow-up (stable, smaller or growing): 4B, referral (note 11d)
        return x.take((Category.C4B, RuleId.A4B_PERSISTENT))
    if x.evolution is Evolution.GROWING:
        # P3, physician to confirm: a growing subsegmental airway nodule is sized as solid
        x.fired.append(RuleId.P3)
        return _solid(x, x.d)
    return x.take((Category.C2, RuleId.A2_SUBSEGMENTAL))


def _cyst(x: LesionState) -> Category | None:
    n = x.n
    kind, change = n.cyst_type, n.cyst_change or CystChange.BASELINE
    if change is CystChange.GROWING_WALL:
        return x.take((Category.C4B, RuleId.C4B_GROWING_WALL))
    if change in (CystChange.GROWING_MULTILOCULAR, CystChange.INCREASED_LOCULATION_OR_OPACITY) or (
        kind is CystType.MULTILOCULAR and change is CystChange.GROWING_CYSTIC_COMPONENT
    ):
        return x.take((Category.C4B, RuleId.C4B_GROWING_MULTILOCULAR))
    if change is CystChange.BECAME_MULTILOCULAR:
        return x.take((Category.C4A, RuleId.C4A_BECAME_MULTILOCULAR))
    if kind is None:
        x.missing.append("cyst.type")
        return None
    if kind is CystType.THIN_WALLED:
        # P5, physician to confirm: thin-walled cyst, not categorized (notes 12a, 12g, 12h)
        x.not_categorized = True
        x.fired.append(RuleId.P5)
        return None
    if change is CystChange.GROWING_CYSTIC_COMPONENT:
        return x.take((Category.C3, RuleId.C3_GROWING_CYSTIC))
    if kind is CystType.MULTILOCULAR:
        size: Hit = (Category.C4A, RuleId.C4A_MULTILOCULAR)
    else:
        size = (Category.C4A, RuleId.C4A_THICK_WALLED)
    if change is CystChange.STABLE:
        # P4, physician to confirm: ACR category 3 takes a 4A lesion stable at the 3-month
        # follow-up (excluding airway nodules); the ontology still lists `stable` as 4A
        return _proven_benign(x) or stepped(x, size, RuleId.P4, STEPS)
    return x.take(size)


def _nodule(x: LesionState) -> Category | None:
    n = x.n
    benign_pattern = any(p in BENIGN_CALCIFICATION_PATTERNS for p in n.calcification_pattern)
    if n.calcification is Calcification.BENIGN or benign_pattern:
        return x.take((Category.C1, RuleId.N1_CALC))
    if n.fat is Fat.PRESENT:
        return x.take((Category.C1, RuleId.N1_FAT))
    attenuation = n.attenuation
    if attenuation is None and n.cavitary:
        # ontology inference I02 (note 12d): a cavitary nodule is managed as solid
        x.fired.append(RuleId.I02)
        attenuation = Attenuation.SOLID
    x.attenuation = attenuation
    if n.solid_component_evolution is not None and attenuation is not Attenuation.PART_SOLID:
        x.notices.append(Notice.EVOLUTION_NOT_APPLICABLE)
    if attenuation is Attenuation.SOLID:
        return _solid(x, x.d)
    if attenuation is Attenuation.PART_SOLID:
        return _part_solid(x)
    if attenuation is Attenuation.GROUND_GLASS:
        return _ground_glass(x)
    x.missing.append("nodule.attenuation")
    return None


def categorize(x: LesionState) -> Category | None:
    """Category of one lesion by the v2022 table."""
    if x.n.lesion is Lesion.AIRWAY:
        return _airway(x)
    if x.n.lesion is Lesion.CYST:
        return _cyst(x)
    return _nodule(x)


# --- exam -------------------------------------------------------------------------------------


def zero(exam: ExamInput, nodules: Sequence[NoduleAssessment], rules: LungRadsRules) -> ZeroCheck:
    """Category 0; infection only suggests it (notes 10b/10c): the size category may be kept."""
    sets: list[ZeroReason] = []
    if exam.comparison is Comparison.PENDING:
        sets.append(ZeroReason.COMPARISON_PENDING)
    if exam.lungs_fully_evaluable is FullyEvaluable.NO:
        sets.append(ZeroReason.NOT_FULLY_EVALUABLE)
    infection = OtherLungFinding.INFECTION in exam.lungs_other_findings
    return ZeroCheck(sets, [ZeroReason.INFECTION] if infection else [], [])


def recommend(
    category: Category,
    nodules: Sequence[NoduleAssessment],
    exam: ExamInput,
    rules: LungRadsRules,
) -> RecommendationKey:
    """Recommendation of a non-zero category; a 4B made only of airway nodules is a referral."""
    at_4b = [a for a in nodules if a.category is Category.C4B]
    if category is Category.C4B and at_4b and all(RuleId.A4B_PERSISTENT in a.rules for a in at_4b):
        return RecommendationKey.CLINICAL_REFERRAL
    return rules.recommendations[category]


TABLE_2022 = Table(
    readings=(TENTH,),
    categorize=categorize,
    zero=zero,
    recommend=recommend,
    pet_ct=frozenset({Category.C4A, Category.C4B, Category.C4X}),
    proposed=frozenset({RuleId.P1, RuleId.P2, RuleId.P3, RuleId.P4, RuleId.P5}),
)
