"""Lung-RADS v2022 category of each lesion and of the exam.

Rule ids are the pack ontology's (`assessment` block of data/forms/lungrads-2022/ontology.yaml):
E0-* / E1-* exam rules, N* nodule rows, A* airway rows, C* cyst rows and the X-4X upgrade; plus
inference I02 and P1-P7, engine rules the ACR table has no row for, awaiting physician review
(docs/forms/lungrads/doi-chieu-ontology-pr90.md §3). A lesion keeps the highest category of the
rows it matches; the exam takes the highest lesion category (note 1) unless an exam rule sets 0.
4X and S are only suggested; the physician decides.
"""

import calendar
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.domain.lungrads.models import (
    BENIGN_CALCIFICATION_PATTERNS,
    AirwayNodule,
    AssessmentStatus,
    Attenuation,
    BonesStatus,
    Calcification,
    Category,
    Comparison,
    CystChange,
    CystType,
    Dims,
    Evolution,
    ExamAssessment,
    ExamInput,
    Fat,
    FollowUpType,
    FollowUpWindow,
    FullyEvaluable,
    GrowthCheck,
    GrowthUnit,
    Juxtapleural,
    Lesion,
    LymphNodes,
    Margin,
    NoduleAssessment,
    NoduleCount,
    NoduleInput,
    Notice,
    OtherLungFinding,
    RecommendationKey,
    RuleId,
    Shape2D,
    SmokingStatus,
    VesselSize,
    ZeroReason,
)
from app.domain.lungrads.rules import (
    D4,
    D6,
    D8,
    D10_JUXTAPLEURAL,
    D15,
    D30,
    LUNGRADS_2022,
    PET_CT_SOLID,
    LungRadsRules,
)

Hit = tuple[Category, RuleId]  # a matching table row: its category and rule id

_JUXTAPLEURAL = frozenset(
    {Juxtapleural.PERIFISSURAL, Juxtapleural.COSTAL_PLEURA, Juxtapleural.MEDIASTINAL_PLEURA}
)
_JUXTAPLEURAL_SHAPES = frozenset({Shape2D.OVAL, Shape2D.LENTIFORM, Shape2D.TRIANGULAR})
_FOLLOW_UP = frozenset({Evolution.STABLE, Evolution.DECREASING})
_COMPONENT_CHANGE = frozenset({Evolution.NEW, Evolution.GROWING})

# ontology field keys named in `missing`
_MEAN = "nodule.mean_diameter_mm"
_SOLID_COMPONENT = "nodule.solid_component_mm"


def round_mm(value: float) -> float:
    """Round to one decimal, halves up (6.25 -> 6.3), as the physician reads it."""
    return float(Decimal(repr(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def mean_diameter(long_mm: float | None, short_mm: float | None) -> float | None:
    """Mean diameter = (long + short) / 2 rounded to one decimal (ACR note 4).

    With a single axis that axis is used as is (the caller reminds the physician).
    """
    if long_mm is not None and short_mm is not None:
        return round_mm((long_mm + short_mm) / 2)
    single = long_mm if long_mm is not None else short_mm
    return round_mm(single) if single is not None else None


def _growth(
    unit: GrowthUnit,
    current: float,
    prior: float,
    threshold: float,
    exam_date: date | None,
    prior_date: date | None,
    rules: LungRadsRules,
) -> GrowthCheck:
    delta = round_mm(current - prior)
    days = (exam_date - prior_date).days if exam_date and prior_date else None
    exceeds = delta > threshold
    within = None if days is None else days <= rules.growth_window_days
    is_growth: bool | None = within if exceeds else False
    return GrowthCheck(
        unit=unit,
        prior=prior,
        current=current,
        delta=delta,
        interval_days=days,
        exceeds_threshold=exceeds,
        within_window=within,
        is_growth=is_growth,
    )


def growth_check(
    current_mean_mm: float,
    prior_mean_mm: float,
    exam_date: date | None,
    prior_date: date | None,
    rules: LungRadsRules = LUNGRADS_2022,
) -> GrowthCheck:
    """Growth per ACR note 6: mean diameter up by more than 1.5 mm within 12 months."""
    return _growth(
        GrowthUnit.MM, current_mean_mm, prior_mean_mm, rules.growth_mm, exam_date, prior_date, rules
    )


def growth_check_volume(
    current_mm3: float,
    prior_mm3: float,
    exam_date: date | None,
    prior_date: date | None,
    rules: LungRadsRules = LUNGRADS_2022,
) -> GrowthCheck:
    """Growth from volumes, used only when no diameters were read: > 2 mm3 in 12 months."""
    return _growth(
        GrowthUnit.MM3, current_mm3, prior_mm3, rules.growth_mm3, exam_date, prior_date, rules
    )


def evolution_conflict(evolution: Evolution | None, growth: GrowthCheck) -> Notice | None:
    """Notice when the dictated evolution disagrees with the measurements.

    The dictated evolution is never changed; the physician decides. An increase above the limit
    is always said, whatever the interval, unless the dictation already agrees.
    """
    if growth.exceeds_threshold and evolution is not Evolution.SLOW_GROWING:
        if growth.within_window is False:
            # question P-3: over 12 months it may be slow growth (note 8)
            return Notice.GROWTH_INTERVAL_OVER_12_MONTHS
        if growth.within_window is None:
            return Notice.GROWTH_INTERVAL_UNKNOWN
    if evolution is Evolution.GROWING and not growth.exceeds_threshold:
        return Notice.GROWTH_BELOW_THRESHOLD
    if growth.is_growth and evolution in (
        Evolution.BASELINE,
        Evolution.NEW,
        Evolution.STABLE,
        Evolution.DECREASING,
        Evolution.SLOW_GROWING,
    ):
        return Notice.GROWTH_NOT_DICTATED
    return None


@dataclass(frozen=True)
class _Size:
    """A size as read: mean diameter (preferred) or volume (ACR note 4)."""

    mm: float | None
    mm3: float | None = None

    @property
    def known(self) -> bool:
        return self.mm is not None or self.mm3 is not None

    def at_least(self, key: str, rules: LungRadsRules) -> bool:
        threshold = rules.threshold(key)
        if self.mm is not None:
            return self.mm >= threshold.mm
        if self.mm3 is not None:
            return self.mm3 >= threshold.mm3
        raise ValueError("size not measured")


@dataclass
class _Lesion:
    """Working state of one lesion while it is categorized."""

    n: NoduleInput
    exam: ExamInput
    rules: LungRadsRules
    d: _Size
    s: _Size
    prior_d: _Size
    prior_s: _Size
    attenuation: Attenuation | None = None
    evolution: Evolution = Evolution.BASELINE
    solid_evolution: Evolution | None = None
    fired: list[RuleId] = field(default_factory=list)
    notices: list[Notice] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    provisional: bool = False
    not_categorized: bool = False

    def ge(self, size: _Size, key: str) -> bool:
        return size.at_least(key, self.rules)

    def take(self, hit: Hit) -> Category:
        self.fired.append(hit[1])
        return hit[0]

    def highest(self, hits: list[Hit]) -> Category:
        """Every matching row fires; the highest category wins."""
        self.fired.extend(rule for _, rule in hits)
        return max((c for c, _ in hits), key=self.rules.rank)

    def need(self, size: _Size, name: str) -> bool:
        if not size.known:
            self.missing.append(name)
        return size.known


# --- size tables (baseline rows); also used for a size-range crossing and for P1 -------------


def _solid_size(x: _Lesion, d: _Size) -> Hit:
    if _juxtapleural_benign(x, d):
        return Category.C2, RuleId.N2_JUXTAPLEURAL
    if not x.ge(d, D6):
        return Category.C2, RuleId.N2_SOLID_BASELINE
    if not x.ge(d, D8):
        return Category.C3, RuleId.N3_SOLID_BASELINE
    if not x.ge(d, D15):
        return Category.C4A, RuleId.N4A_SOLID_BASELINE
    return Category.C4B, RuleId.N4B_SOLID_BASELINE


def _part_solid_size(x: _Lesion, d: _Size, s: _Size) -> Hit | None:
    if not x.ge(d, D6):
        return Category.C2, RuleId.N2_PART_SOLID_BASELINE
    if not s.known:
        return None
    if x.ge(s, D8):
        return Category.C4B, RuleId.N4B_PART_SOLID_BASELINE
    if x.ge(s, D6):
        return Category.C4A, RuleId.N4A_PART_SOLID_BASELINE
    return Category.C3, RuleId.N3_PART_SOLID_BASELINE


def _ground_glass_size(x: _Lesion, d: _Size) -> Hit:
    if not x.ge(d, D30):
        return Category.C2, RuleId.N2_GGN_SMALL
    return Category.C3, RuleId.N3_GGN_LARGE


def _juxtapleural_benign(x: _Lesion, d: _Size) -> bool:
    """N2-JUXTAPLEURAL: juxtapleural, solid, smooth, oval/lentiform/triangular, mean < 10 mm."""
    n = x.n
    return (
        n.juxtapleural in _JUXTAPLEURAL
        and x.attenuation is Attenuation.SOLID
        and n.margin is Margin.SMOOTH
        and n.shape_2d in _JUXTAPLEURAL_SHAPES
        and not x.ge(d, D10_JUXTAPLEURAL)
    )


# --- follow-up: size-range crossing (note 5) and stepped management ---------------------------


def _follow_up(x: _Lesion, size: Hit, prior_size: Hit | None) -> Category:
    """Stable or smaller nodule: the size row if it crossed into a higher size range, else steps.

    ACR note 5: the size thresholds apply when a nodule crosses into a higher size range, even
    without meeting the definition of growth.
    """
    if prior_size is not None and x.rules.rank(size[0]) > x.rules.rank(prior_size[0]):
        return x.take(size)
    return _stepped(x, size, RuleId.P1)


def _stepped(x: _Lesion, size: Hit, proposal: RuleId) -> Category:
    """Stepped management of a stable lesion by its prior category.

    `proposal` fires where the ontology has no row: P1 for a nodule, P4 for a cyst.
    """
    n, exam = x.n, x.exam
    prior = n.prior_category or exam.prior_category
    follow_up = n.follow_up_type or exam.follow_up_type
    if n.proven_benign and prior in (None, Category.C4B, Category.C4X):
        return x.take((Category.C2, RuleId.N2_PROVEN_BENIGN))
    if prior in (Category.C3, Category.C4A) and follow_up is None:
        x.notices.append(Notice.STEP_INTERVAL_UNKNOWN)
    if prior is Category.C3 and follow_up in (None, FollowUpType.FU_6M):
        return x.take((Category.C2, RuleId.N2_STEP_FROM_3))
    if prior is Category.C4A and follow_up in (None, FollowUpType.FU_3M):
        # the ontology row is for nodules only; a cyst steps down under P4
        rule = RuleId.N3_STEP_FROM_4A if proposal is RuleId.P1 else proposal
        return x.take((Category.C3, rule))
    # P1 / P4, physician to confirm (formerly L-F4..L-F6 of the review spec)
    x.fired.append(proposal)
    if prior is Category.C2:
        return Category.C2
    if prior is Category.C0 and follow_up is FollowUpType.FU_1_3M:
        # the 1-3 month repeat after a category 0 is categorized as a first reading
        return size[0]
    if prior is None:
        x.notices.append(Notice.PRIOR_CATEGORY_UNKNOWN)
    # one step below the size category ...
    stepped = x.rules.step_down.get(size[0], size[0])
    if prior in (Category.C3, Category.C4A):
        # ... and, at another interval than the ACR step's, never lower than that step
        x.notices.append(Notice.STEP_OTHER_INTERVAL)
        return max(stepped, x.rules.step_down[prior], key=x.rules.rank)
    return stepped


def _prior_size(x: _Lesion, attenuation: Attenuation) -> Hit | None:
    if not x.prior_d.known:
        return None
    if attenuation is Attenuation.SOLID:
        return _solid_size(x, x.prior_d)
    if attenuation is Attenuation.PART_SOLID:
        return _part_solid_size(x, x.prior_d, x.prior_s)
    return _ground_glass_size(x, x.prior_d)


# --- per attenuation and lesion ---------------------------------------------------------------


def _solid(x: _Lesion, d: _Size) -> Category | None:
    if not x.need(d, _MEAN):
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


def _part_solid(x: _Lesion) -> Category | None:
    d, s = x.d, x.s
    if not x.need(d, _MEAN):
        return None
    evo = x.evolution
    if evo is Evolution.SLOW_GROWING:
        return x.take((Category.C4B, RuleId.N4B_SLOW_GROWING))
    if evo is Evolution.NEW:
        return _new_part_solid(x)
    if evo is Evolution.GROWING or x.solid_evolution in _COMPONENT_CHANGE:
        # physician to confirm: a growing part-solid nodule is categorized by its solid
        # component as a new or growing one (the rows read nodule.solid_component_evolution)
        if not x.need(s, _SOLID_COMPONENT):
            return None
        if x.ge(s, D4):
            return x.take((Category.C4B, RuleId.N4B_PART_SOLID_NEW_COMPONENT))
        return x.take((Category.C4A, RuleId.N4A_PART_SOLID_NEW_COMPONENT))
    size = _part_solid_size(x, d, s)
    if size is None:
        x.need(s, _SOLID_COMPONENT)
        return None
    if evo is Evolution.BASELINE:
        return x.take(size)
    return _follow_up(x, size, _prior_size(x, Attenuation.PART_SOLID))


def _new_part_solid(x: _Lesion) -> Category | None:
    """New part-solid nodule: a new nodule has a new solid component."""
    d, s = x.d, x.s
    small = not x.ge(d, D6)
    hits: list[Hit] = []
    if small:
        hits.append((Category.C3, RuleId.N3_PART_SOLID_NEW))
    if s.known:
        if x.ge(s, D4):
            hits.append((Category.C4B, RuleId.N4B_PART_SOLID_NEW_COMPONENT))
        elif not small:
            # ACR 4A: part-solid >= 6 mm with a new or growing < 4 mm solid component
            hits.append((Category.C4A, RuleId.N4A_PART_SOLID_NEW_COMPONENT))
    elif small:
        # a solid component >= 4 mm would make it 4B: 3 is a lower bound
        x.missing.append(_SOLID_COMPONENT)
        x.notices.append(Notice.SOLID_COMPONENT_NOT_MEASURED)
        x.provisional = True
    else:
        x.missing.append(_SOLID_COMPONENT)
        return None
    return x.highest(hits)


def _ground_glass(x: _Lesion) -> Category | None:
    d = x.d
    if not x.need(d, _MEAN):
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
    if evo in _FOLLOW_UP and prior_size is not None and prior_size[0] is Category.C2:
        return x.take(size)  # crossed 30 mm (note 5)
    # stable, decreasing or slowly growing >= 30 mm
    return x.take((Category.C2, RuleId.N2_GGN_LARGE_STABLE))


def _airway(x: _Lesion) -> Category | None:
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


def _cyst(x: _Lesion) -> Category | None:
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
        return _stepped(x, size, RuleId.P4)
    return x.take(size)


def _nodule(x: _Lesion) -> Category | None:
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


def _categorize(x: _Lesion) -> Category | None:
    if x.n.lesion is Lesion.AIRWAY:
        return _airway(x)
    if x.n.lesion is Lesion.CYST:
        return _cyst(x)
    return _nodule(x)


# --- lesion and exam --------------------------------------------------------------------------


def _measure(notices: list[Notice], dims: Dims | None, mean: float | None) -> float | None:
    if dims is not None:
        if dims.short_mm is None:
            notices.append(Notice.MEAN_FROM_SINGLE_AXIS)
        return mean_diameter(dims.long_mm, dims.short_mm)
    return round_mm(mean) if mean is not None else None


def _resolve_evolution(
    x: _Lesion, mean: float | None, prior_mean: float | None
) -> tuple[GrowthCheck | None, Notice | None]:
    n, exam = x.n, x.exam
    growth, notice = None, None
    if mean is not None and prior_mean is not None:
        growth = growth_check(mean, prior_mean, exam.exam_date, exam.comparison_date, x.rules)
    elif n.volume_mm3 is not None and n.prior_volume_mm3 is not None:
        growth = growth_check_volume(
            n.volume_mm3, n.prior_volume_mm3, exam.exam_date, exam.comparison_date, x.rules
        )
    dictated = n.airway_evolution if n.lesion is Lesion.AIRWAY else n.evolution
    if growth is not None:
        notice = evolution_conflict(dictated, growth)
        if notice is not None:
            x.notices.append(notice)
    evo = dictated
    if evo is None:
        if growth is None:
            evo = Evolution.BASELINE
        elif growth.is_growth:
            evo = Evolution.GROWING
        else:
            evo = Evolution.STABLE  # a size-range crossing still applies (note 5)
    x.evolution = evo
    return growth, notice


def _solid_growth(x: _Lesion) -> tuple[GrowthCheck | None, Notice | None]:
    """Growth of the solid component; sets the evolution the part-solid rows read.

    What was said of the nodule speaks for its component too: against it, measured growth is
    only reminded. With nothing said, growth within 12 months counts, as it does for a nodule.
    """
    n, exam = x.n, x.exam
    x.solid_evolution = n.solid_component_evolution
    if n.attenuation is not Attenuation.PART_SOLID:
        return None, None
    dates = exam.exam_date, exam.comparison_date
    if x.s.mm is not None and x.prior_s.mm is not None:
        growth = growth_check(x.s.mm, x.prior_s.mm, *dates, x.rules)
    elif x.s.mm3 is not None and x.prior_s.mm3 is not None:
        growth = growth_check_volume(x.s.mm3, x.prior_s.mm3, *dates, x.rules)
    else:
        return None, None
    said = n.solid_component_evolution or n.evolution
    notice = evolution_conflict(said, growth)
    if n.solid_component_evolution is None and notice is Notice.GROWTH_BELOW_THRESHOLD:
        notice = None  # the nodule was said to grow, not its component
    if notice is not None and notice not in x.notices:
        x.notices.append(notice)
    if said is None and growth.is_growth:
        x.solid_evolution = Evolution.GROWING
    return growth, notice


def assess_nodule(
    n: NoduleInput,
    exam: ExamInput | None = None,
    position: int = 1,
    rules: LungRadsRules = LUNGRADS_2022,
) -> NoduleAssessment:
    """Lung-RADS category of one lesion with the rules that fired."""
    exam = exam or ExamInput()
    notices: list[Notice] = []
    mean = _measure(notices, n.size, n.mean_diameter_mm)
    solid_mean = round_mm(n.solid_component_mm) if n.solid_component_mm is not None else None
    prior_mean = _measure([], n.prior_size, None)
    prior_solid = n.prior_solid_component_mm
    x = _Lesion(
        n=n,
        exam=exam,
        rules=rules,
        d=_Size(mean, n.volume_mm3),
        s=_Size(solid_mean, n.solid_component_volume_mm3),
        prior_d=_Size(prior_mean, n.prior_volume_mm3),
        prior_s=_Size(
            round_mm(prior_solid) if prior_solid is not None else None,
            n.prior_solid_component_volume_mm3,
        ),
        notices=notices,
    )
    is_cyst = n.lesion is Lesion.CYST
    growth, growth_notice = (None, None) if is_cyst else _resolve_evolution(x, mean, prior_mean)
    solid_growth, solid_notice = _solid_growth(x)
    category = _categorize(x)
    if category is None:
        status = (
            AssessmentStatus.NOT_CATEGORIZED if x.not_categorized else AssessmentStatus.INSUFFICIENT
        )
    else:
        status = AssessmentStatus.PROVISIONAL if x.provisional else AssessmentStatus.COMPLETE
    mismatch = _mismatch(n.physician_category, category, rules)
    if mismatch:
        x.notices.append(Notice.CATEGORY_MISMATCH)
    suggest_4x = _suggest_4x(x, category)
    if suggest_4x:
        x.fired.append(RuleId.X_4X)
    return NoduleAssessment(
        nodule_id=n.id,
        position=position,
        category=category,
        status=status,
        rules=x.fired,
        mean_diameter_mm=mean,
        solid_component_mm=solid_mean,
        evolution=None if is_cyst else x.evolution,
        growth=growth,
        growth_notice=growth_notice,
        solid_growth=solid_growth,
        solid_growth_notice=solid_notice,
        missing=x.missing,
        notices=x.notices,
        suggest_4x=suggest_4x,
        category_mismatch=mismatch,
    )


def _mismatch(stated: Category | None, computed: Category | None, rules: LungRadsRules) -> bool:
    """A category the physician said that differs from the computed one.

    Nothing to compare without both. 4X said on a category 3-4B is the physician's upgrade
    (X-4X), not a mismatch.
    """
    if stated is None or computed is None or stated is computed:
        return False
    return not (stated is Category.C4X and computed in rules.four_x_eligible)


def _suggest_4x(x: _Lesion, category: Category | None) -> bool:
    """X-4X suggestion: category 3-4B with spiculation, nodes or another suspicious feature."""
    if category not in x.rules.four_x_eligible:
        return False
    return bool(
        x.n.margin is Margin.SPICULATED
        or x.exam.lymph_mediastinal_hilar is LymphNodes.PRESENT
        or x.n.suspicious_features
    )


def _s_reasons(exam: ExamInput, rules: LungRadsRules) -> list[str]:
    """S suggestion triggers (proposal P6), named by their ontology field."""
    aorta, artery = exam.aorta_ascending_diameter_mm, exam.pulmonary_artery_diameter_mm
    triggers = (
        ("incidental.significant", exam.incidental_significant),
        ("aorta.ascending_diameter_mm", aorta is not None and aorta >= rules.aorta_dilated_mm),
        (
            "pulmonary_artery.diameter_mm",
            artery is not None and artery >= rules.pulmonary_artery_dilated_mm,
        ),
        ("coronary.calcification", exam.coronary_calcification in rules.s_coronary_calcification),
        ("bones.status", exam.bones_status is BonesStatus.SUSPICIOUS),
    )
    return [*(name for name, fired in triggers if fired), *exam.extrapulmonary_masses]


# rules under the category of a lesion that wait for a physician (P6 and P7 are of the exam)
_PROPOSED = frozenset({RuleId.P1, RuleId.P2, RuleId.P3, RuleId.P4, RuleId.P5})


def _awaiting_review(
    category: Category | None,
    zero: Sequence[ZeroReason],
    nodules: list[NoduleAssessment],
    s_reasons: list[str],
    rules: LungRadsRules,
) -> list[RuleId]:
    """Proposed rules the result rests on: under the deciding lesion, category 0, S."""
    found: list[RuleId] = []
    if zero:
        if any(a.category and rules.rank(a.category) > rules.rank(Category.C2) for a in nodules):
            found.append(RuleId.P7)
    else:
        for a in nodules:
            decides = a.category is category or (a.category is None and category is Category.C1)
            found += [r for r in a.rules if decides and r in _PROPOSED and r not in found]
    if any(r != "incidental.significant" for r in s_reasons):
        found.append(RuleId.P6)
    return found


def _vessel(size_mm: float | None, dilated: float, aneurysm: float | None) -> VesselSize | None:
    if size_mm is None:
        return None
    if aneurysm is not None and size_mm >= aneurysm:
        return VesselSize.ANEURYSM
    return VesselSize.DILATED if size_mm >= dilated else VesselSize.NORMAL


def uspstf_eligibility(
    exam: ExamInput, rules: LungRadsRules = LUNGRADS_2022
) -> tuple[bool | None, list[str]]:
    """USPSTF 2021 screening eligibility (ontology `eligibility`).

    Age 50-80, >= 20 pack-years, and smoking now or quit within 15 years. A failed criterion
    decides; otherwise missing data gives None with the missing ontology fields.
    """
    low, high = rules.uspstf_age
    age_ok = low <= exam.age <= high if exam.age is not None else exam.age_50_80
    status = exam.smoking_status
    quit_too_long = (
        status is SmokingStatus.FORMER
        and exam.years_since_quit is not None
        and exam.years_since_quit > rules.uspstf_years_since_quit
    )
    if (
        age_ok is False
        or (status is not None and status not in rules.uspstf_smoking_status)
        or (exam.pack_years is not None and exam.pack_years < rules.uspstf_pack_years)
        or quit_too_long
    ):
        return False, []
    missing = [
        name
        for name, value in (
            ("exam.age_50_80", age_ok),
            ("exam.smoking_status", status),
            ("exam.pack_years", exam.pack_years),
        )
        if value is None
    ]
    if status is SmokingStatus.FORMER and exam.years_since_quit is None:
        missing.append("exam.years_since_quit")
    return (None, missing) if missing else (True, [])


def _nodule_count(exam: ExamInput, notices: list[Notice]) -> NoduleCount:
    """The dictated count, else the described nodules (a cyst or airway nodule is not one)."""
    described = sum(n.lesion is Lesion.NODULE for n in exam.nodules)
    if described == 0:
        counted = NoduleCount.NONE
    elif described == 1:
        counted = NoduleCount.SINGLE
    else:
        counted = NoduleCount.MULTIPLE_LT10 if described < 10 else NoduleCount.MULTIPLE_GT10
    dictated = exam.lungs_nodule_count
    if dictated is None:
        return counted
    order = list(NoduleCount)
    several = dictated in (NoduleCount.MULTIPLE_LT10, NoduleCount.MULTIPLE_GT10)
    if described == 0 and dictated is not NoduleCount.NONE:
        notices.append(Notice.NODULES_NOT_DESCRIBED)
    elif order.index(dictated) < order.index(counted) or (several and described == 1):
        notices.append(Notice.NODULE_COUNT_MISMATCH)
    return dictated


def _add_months(start: date, months: int) -> date:
    """Same day `months` later; the last day of the month when that day does not exist."""
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def _follow_up_window(
    recommendation: RecommendationKey | None, exam_date: date | None, rules: LungRadsRules
) -> FollowUpWindow | None:
    """Next low-dose CT, counted from this exam (ACR note 2)."""
    months = rules.follow_up_months.get(recommendation) if recommendation else None
    if months is None:
        return None
    low, high = months
    return FollowUpWindow(
        months_min=low,
        months_max=high,
        earliest=_add_months(exam_date, low) if exam_date else None,
        latest=_add_months(exam_date, high) if exam_date else None,
    )


_PET_CT_CATEGORIES = frozenset({Category.C4A, Category.C4B, Category.C4X})


def _consider_pet_ct(
    category: Category | None,
    exam: ExamInput,
    nodules: list[NoduleAssessment],
    rules: LungRadsRules,
) -> bool:
    """At 4A-4X, PET/CT may be considered for a solid nodule or solid component >= 8 mm."""
    if category not in _PET_CT_CATEGORIES:
        return False
    for n, a in zip(exam.nodules, nodules, strict=True):
        if n.lesion is not Lesion.NODULE:
            continue
        if n.attenuation is Attenuation.SOLID:
            size = _Size(a.mean_diameter_mm, n.volume_mm3)
        elif n.attenuation is Attenuation.PART_SOLID:
            size = _Size(a.solid_component_mm, n.solid_component_volume_mm3)
        else:
            continue
        if size.known and size.at_least(PET_CT_SOLID, rules):
            return True
    return False


_ZERO_RULES = {
    ZeroReason.COMPARISON_PENDING: RuleId.E0_PRIOR,
    ZeroReason.NOT_FULLY_EVALUABLE: RuleId.E0_NOT_EVALUABLE,
    ZeroReason.INFECTION: RuleId.E0_INFECTION,
}


def _zero_reasons(exam: ExamInput) -> list[ZeroReason]:
    reasons: list[ZeroReason] = []
    if exam.comparison is Comparison.PENDING:
        reasons.append(ZeroReason.COMPARISON_PENDING)
    if exam.lungs_fully_evaluable is FullyEvaluable.NO:
        reasons.append(ZeroReason.NOT_FULLY_EVALUABLE)
    if OtherLungFinding.INFECTION in exam.lungs_other_findings:
        reasons.append(ZeroReason.INFECTION)
    return reasons


def recommendation_for(
    category: Category,
    nodules: list[NoduleAssessment] | None = None,
    rules: LungRadsRules = LUNGRADS_2022,
) -> RecommendationKey:
    """Recommendation of a non-zero category; a 4B made only of airway nodules is a referral."""
    if category is Category.C4B and nodules:
        at_4b = [a for a in nodules if a.category is Category.C4B]
        if at_4b and all(RuleId.A4B_PERSISTENT in a.rules for a in at_4b):
            return RecommendationKey.CLINICAL_REFERRAL
    return rules.recommendations[category]


def assess_exam(exam: ExamInput, rules: LungRadsRules = LUNGRADS_2022) -> ExamAssessment:
    """Exam category: not applicable for a known cancer, else the highest lesion or 0.

    Category 0 is set while the prior CT is located or the lungs cannot be fully evaluated; for
    findings suggesting infection it is only suggested (`suggest_0`).
    """
    notices: list[Notice] = []
    eligible, eligible_missing = uspstf_eligibility(exam, rules)
    nodule_count = _nodule_count(exam, notices)
    not_applicable = ExamAssessment(
        rules_version=rules.rules_version,
        applicable=False,
        category=None,
        nodule_category=None,
        recommendation=RecommendationKey.NOT_APPLICABLE,
        notices=notices,
        nodule_count=nodule_count,
        uspstf_eligible=eligible,
        uspstf_missing=eligible_missing,
        ascending_aorta=_vessel(
            exam.aorta_ascending_diameter_mm, rules.aorta_dilated_mm, rules.aorta_aneurysm_mm
        ),
        pulmonary_artery=_vessel(
            exam.pulmonary_artery_diameter_mm, rules.pulmonary_artery_dilated_mm, None
        ),
        follow_up_type=exam.follow_up_type,
        follow_up_type_derived=exam.follow_up_type_derived,
    )
    if exam.known_lung_cancer:
        return not_applicable  # `not_applicable_when` (ACR note 16)
    nodules = [assess_nodule(n, exam, i, rules) for i, n in enumerate(exam.nodules, start=1)]
    categories = [a.category for a in nodules if a.category is not None]
    # nodules were said but none is described: "no nodule" (category 1) would be wrong
    undescribed = Notice.NODULES_NOT_DESCRIBED in notices
    nodule_category = max(categories, key=rules.rank, default=None if undescribed else Category.C1)
    reasons = _zero_reasons(exam)
    fired = [_ZERO_RULES[reason] for reason in reasons]
    if (
        nodule_count is NoduleCount.NONE
        and not categories
        and not any(n.lesion is Lesion.NODULE for n in exam.nodules)
    ):
        fired.append(RuleId.E1_NO_NODULES)
    # E0-INFECTION is suggest_only (notes 10b/10c): the physician may keep the size category
    zero = [reason for reason in reasons if reason is not ZeroReason.INFECTION]
    category: Category | None
    recommendation: RecommendationKey | None
    if zero:
        # physician to confirm (proposal P7): category 0 wins over every other category
        category = Category.C0
        recommendation = rules.zero_recommendations[zero[0]]
    else:
        category = nodule_category
        recommendation = (
            recommendation_for(nodule_category, nodules, rules) if nodule_category else None
        )
    suggest_0 = category is not Category.C0 and ZeroReason.INFECTION in reasons
    suggested = rules.zero_recommendations[ZeroReason.INFECTION] if suggest_0 else None
    s_reasons = _s_reasons(exam, rules)
    mismatch = _mismatch(exam.impression_category, category, rules)
    if mismatch:
        notices.append(Notice.CATEGORY_MISMATCH)
    # the values shared with the not-applicable result are already validated
    return not_applicable.model_copy(
        update={
            "applicable": True,
            "category": category,
            "nodule_category": nodule_category,
            "rules": fired,
            "zero_reasons": zero,
            "recommendation": recommendation,
            "nodules": nodules,
            "complete": not undescribed
            and all(
                a.status in (AssessmentStatus.COMPLETE, AssessmentStatus.NOT_CATEGORIZED)
                for a in nodules
            ),
            "suggest_0": suggest_0,
            "suggested_recommendation": suggested,
            "suggested_follow_up": (
                _follow_up_window(suggested, exam.exam_date, rules) if suggested else None
            ),
            "suggest_4x": any(a.suggest_4x for a in nodules),
            "suggest_s": bool(s_reasons),
            "s_reasons": s_reasons,
            "awaiting_review": _awaiting_review(category, zero, nodules, s_reasons, rules),
            "notices": notices,
            "category_mismatch": mismatch,
            "consider_pet_ct": _consider_pet_ct(category, exam, nodules, rules),
            "follow_up": _follow_up_window(recommendation, exam.exam_date, rules),
        }
    )


def follow_up_window(
    recommendation: RecommendationKey, exam_date: date | None, rules: LungRadsRules = LUNGRADS_2022
) -> FollowUpWindow | None:
    """Next low-dose CT for a recommendation, counted from this exam (ACR note 2).

    For a category the physician set instead of the computed one.
    """
    return _follow_up_window(recommendation, exam_date, rules)
