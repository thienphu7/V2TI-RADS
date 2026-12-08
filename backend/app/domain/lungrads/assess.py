"""Lung-RADS v2022 category of each nodule and of the exam.

Rule ids follow the physician-review spec (DAC-TA-LUNG-RADS §4): R0-R7 general rules, L-B*
benign, L-J1 juxtapleural, L-S* solid, L-P* part-solid, L-G* non-solid, L-A* airway, L-C* cyst,
L-SG slow growth, L-F* stepped management at follow-up. 4X and S are only suggested; the
physician decides.
"""

import calendar
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.domain.lungrads.models import (
    BENIGN_CALCIFICATIONS,
    AirwayLevel,
    AssessmentStatus,
    Category,
    CystChange,
    CystWall,
    Evolution,
    ExamAssessment,
    ExamInput,
    ExamPurpose,
    FollowUpType,
    FollowUpWindow,
    GrowthCheck,
    GrowthUnit,
    Margin,
    NoduleAssessment,
    NoduleCount,
    NoduleInput,
    NoduleType,
    Notice,
    RecommendationKey,
    Shape2D,
    SmokingStatus,
    VesselSize,
    ZeroReason,
)
from app.domain.lungrads.rules import (
    BASELINE,
    GGN_LARGE,
    JUXTAPLEURAL,
    LARGE,
    LUNGRADS_2022,
    SMALL,
    SUSPICIOUS,
    LungRadsRules,
)

Hit = tuple[Category, str]  # a matching table row: its category and rule id

_JUXTAPLEURAL_SHAPES = frozenset({Shape2D.OVAL, Shape2D.LENTIFORM, Shape2D.TRIANGULAR})
_FOLLOW_UP = frozenset({Evolution.STABLE, Evolution.DECREASED})


def round_mm(value: float) -> float:
    """Round to one decimal, halves up (6.25 -> 6.3), as the physician reads it."""
    return float(Decimal(repr(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def mean_diameter(long_mm: float | None, short_mm: float | None) -> float | None:
    """Mean diameter = (long + short) / 2 rounded to one decimal (R4, ACR note 4).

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
    """Growth per ACR note 6: mean diameter up by more than 1.5 mm within 12 months (R5)."""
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
    """Growth from volumes, used only when no diameters were read (R4): > 2 mm3 in 12 months."""
    return _growth(
        GrowthUnit.MM3, current_mm3, prior_mm3, rules.growth_mm3, exam_date, prior_date, rules
    )


def evolution_conflict(evolution: Evolution | None, growth: GrowthCheck) -> Notice | None:
    """Notice when the dictated evolution disagrees with the measurements (R5).

    The dictated evolution is never changed; the physician decides.
    """
    if growth.exceeds_threshold and evolution in (None, Evolution.GROWING):
        if growth.within_window is False:
            # physician to confirm (spec §4 R5): over 12 months may be slow growth (note 8)
            return Notice.GROWTH_INTERVAL_OVER_12_MONTHS
        if growth.within_window is None:
            return Notice.GROWTH_INTERVAL_UNKNOWN
    if evolution is Evolution.GROWING and not growth.exceeds_threshold:
        return Notice.GROWTH_BELOW_THRESHOLD
    if growth.is_growth and evolution in (
        Evolution.BASELINE,
        Evolution.STABLE,
        Evolution.DECREASED,
        Evolution.SLOW_GROWING,
    ):
        return Notice.GROWTH_NOT_DICTATED
    return None


@dataclass(frozen=True)
class _Size:
    """A size as read: mean diameter (preferred) or volume (R4)."""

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
class _Nodule:
    """Working state of one nodule while it is categorized."""

    n: NoduleInput
    exam: ExamInput
    rules: LungRadsRules
    d: _Size
    s: _Size
    prior_d: _Size
    prior_s: _Size
    evolution: Evolution = Evolution.BASELINE
    fired: list[str] = field(default_factory=list)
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
        """R0: every matching row fires, the highest category wins."""
        self.fired.extend(rule for _, rule in hits)
        if len(hits) > 1:
            self.fired.append("R0")
        return max((c for c, _ in hits), key=self.rules.rank)

    def need(self, size: _Size, name: str) -> bool:
        if not size.known:
            self.missing.append(name)
        return size.known


# --- size tables (baseline rows); also used for R6 and L-F5 ---------------------------------


def _solid_size(x: _Nodule, d: _Size) -> Hit:
    if _juxtapleural_benign(x, d):
        return Category.C2, "L-J1"
    if not x.ge(d, BASELINE):
        return Category.C2, "L-S1"
    if not x.ge(d, SUSPICIOUS):
        return Category.C3, "L-S2"
    if not x.ge(d, LARGE):
        return Category.C4A, "L-S3"
    return Category.C4B, "L-S4"


def _part_solid_size(x: _Nodule, d: _Size, s: _Size) -> Hit | None:
    if not x.ge(d, BASELINE):
        return Category.C2, "L-P1"
    if not s.known:
        return None
    if x.ge(s, SUSPICIOUS):
        return Category.C4B, "L-P4"
    if x.ge(s, BASELINE):
        return Category.C4A, "L-P3"
    return Category.C3, "L-P2"


def _non_solid_size(x: _Nodule, d: _Size) -> Hit:
    if not x.ge(d, GGN_LARGE):
        return Category.C2, "L-G1"
    return Category.C3, "L-G3"


def _juxtapleural_benign(x: _Nodule, d: _Size) -> bool:
    """L-J1: juxtapleural, solid, smooth, oval/lentiform/triangular, mean < 10 mm."""
    n = x.n
    return (
        n.juxtapleural
        and n.type is NoduleType.SOLID
        and n.margin is Margin.SMOOTH
        and n.shape_2d in _JUXTAPLEURAL_SHAPES
        and not x.ge(d, JUXTAPLEURAL)
    )


# --- follow-up: threshold crossing (R6) and stepped management (L-F*) -------------------------


def _follow_up(x: _Nodule, size: Hit, prior_size: Hit | None) -> Category:
    """Stable or smaller nodule: R6 if it crossed into a higher size range, else L-F*."""
    if prior_size is not None and x.rules.rank(size[0]) > x.rules.rank(prior_size[0]):
        x.fired.extend((size[1], "R6"))
        return size[0]
    return _stepped(x, size)


def _stepped(x: _Nodule, size: Hit) -> Category:
    n, exam = x.n, x.exam
    prior = n.prior_category or exam.prior_category
    follow_up = n.follow_up_type or exam.follow_up_type
    if n.proven_benign and prior in (None, Category.C4B, Category.C4X):
        return x.take((Category.C2, "L-F3"))
    if prior is Category.C3 and follow_up in (None, FollowUpType.FU_6M):
        return x.take((Category.C2, "L-F1"))
    if prior is Category.C4A and follow_up in (None, FollowUpType.FU_3M):
        return x.take((Category.C3, "L-F2"))
    if prior is Category.C2:
        return x.take((Category.C2, "L-F4"))
    if prior is Category.C0:
        x.fired.append("L-F6")
        if follow_up is FollowUpType.FU_1_3M:
            # physician to confirm (spec §4.2 L-F6): the 1-3 month repeat is categorized as
            # the first reading, without a step down
            return x.take(size)
    elif prior is None:
        x.notices.append(Notice.PRIOR_CATEGORY_UNKNOWN)
    # physician to confirm (spec §4.2 L-F5, revised §8): one step below the size category
    x.fired.extend((size[1], "L-F5"))
    return x.rules.step_down.get(size[0], size[0])


def _prior_size(x: _Nodule, table: str) -> Hit | None:
    if not x.prior_d.known:
        return None
    if table == "solid":
        return _solid_size(x, x.prior_d)
    if table == "part_solid":
        return _part_solid_size(x, x.prior_d, x.prior_s)
    return _non_solid_size(x, x.prior_d)


# --- per type ---------------------------------------------------------------------------------


def _solid(x: _Nodule, d: _Size) -> Category | None:
    if not x.need(d, "mean_mm"):
        return None
    evo = x.evolution
    if evo is Evolution.BASELINE:
        return x.take(_solid_size(x, d))
    if evo is Evolution.NEW:
        if _juxtapleural_benign(x, d):
            return x.take((Category.C2, "L-J1"))
        if not x.ge(d, SMALL):
            return x.take((Category.C2, "L-S5"))
        if not x.ge(d, BASELINE):
            return x.take((Category.C3, "L-S6"))
        if not x.ge(d, SUSPICIOUS):
            return x.take((Category.C4A, "L-S7"))
        return x.take((Category.C4B, "L-S8"))
    if evo is Evolution.GROWING:
        if not x.ge(d, SUSPICIOUS):
            return x.take((Category.C4A, "L-S9"))
        return x.take((Category.C4B, "L-S8"))
    if evo is Evolution.SLOW_GROWING:
        return x.take((Category.C4B, "L-SG"))
    return _follow_up(x, _solid_size(x, d), _prior_size(x, "solid"))


def _part_solid(x: _Nodule) -> Category | None:
    d, s = x.d, x.s
    if not x.need(d, "mean_mm"):
        return None
    evo = x.evolution
    if evo is Evolution.SLOW_GROWING:
        return x.take((Category.C4B, "L-SG"))
    if evo is Evolution.NEW:
        return _new_part_solid(x)
    if evo in (Evolution.GROWING, Evolution.NEW_SOLID_COMPONENT):
        if not x.need(s, "solid_mean_mm"):
            return None
        if x.ge(s, SMALL):
            return x.take((Category.C4B, "L-P7"))
        return x.take((Category.C4A, "L-P6"))
    size = _part_solid_size(x, d, s)
    if size is None:
        x.need(s, "solid_mean_mm")
        return None
    if evo is Evolution.BASELINE:
        return x.take(size)
    return _follow_up(x, size, _prior_size(x, "part_solid"))


def _new_part_solid(x: _Nodule) -> Category | None:
    """New part-solid nodule: a new nodule has a new solid component (L-P5..P7, R0)."""
    d, s = x.d, x.s
    small = not x.ge(d, BASELINE)
    hits: list[Hit] = []
    if small:
        hits.append((Category.C3, "L-P5"))
    if s.known:
        if x.ge(s, SMALL):
            hits.append((Category.C4B, "L-P7"))
        elif not small:
            # ACR 4A: part-solid >= 6 mm with a new or growing < 4 mm solid component
            hits.append((Category.C4A, "L-P6"))
    elif small:
        # a solid component >= 4 mm would make it 4B: 3 is a lower bound
        x.missing.append("solid_mean_mm")
        x.notices.append(Notice.SOLID_COMPONENT_NOT_MEASURED)
        x.provisional = True
    else:
        x.missing.append("solid_mean_mm")
        return None
    return x.highest(hits)


def _non_solid(x: _Nodule) -> Category | None:
    d = x.d
    if not x.need(d, "mean_mm"):
        return None
    size = _non_solid_size(x, d)
    if size[0] is Category.C2:
        return x.take(size)  # L-G1: < 30 mm whatever the evolution
    evo = x.evolution
    if evo in (Evolution.BASELINE, Evolution.NEW):
        return x.take(size)  # L-G3
    if evo is Evolution.GROWING:
        # physician to confirm (spec §4.1 L-G4): ACR gives no row; 3, consider 4X if doubled
        x.notices.append(Notice.CONSIDER_4X_GGN_GROWTH)
        return x.take((Category.C3, "L-G4"))
    prior_size = _prior_size(x, "non_solid")
    if evo in _FOLLOW_UP and prior_size is not None and prior_size[0] is Category.C2:
        x.fired.extend((size[1], "R6"))
        return size[0]
    # stable, decreased or slowly growing >= 30 mm
    return x.take((Category.C2, "L-G2"))


def _airway(x: _Nodule) -> Category | None:
    n = x.n
    if n.airway_air_no_soft_tissue:
        return x.take((Category.C2, "L-A4"))
    if n.airway_level is None:
        x.missing.append("airway_level")
        return None
    first_seen = x.evolution in (Evolution.BASELINE, Evolution.NEW)
    if n.airway_level is AirwayLevel.SEGMENTAL_OR_PROXIMAL:
        if first_seen:
            return x.take((Category.C4A, "L-A2"))
        # persistent at follow-up (stable, smaller or growing): 4B, referral (note 11)
        return x.take((Category.C4B, "L-A3"))
    if x.evolution is Evolution.GROWING:
        # physician to confirm (spec §4.1 L-A5, added §8): growing subsegmental -> solid rules
        x.fired.append("L-A5")
        return _solid(x, x.d)
    return x.take((Category.C2, "L-A1"))


def _cyst(x: _Nodule) -> Category | None:
    n = x.n
    if n.cavitary:
        x.fired.append("L-C8")
        return _solid(x, x.d)
    changes = set(n.cyst_change)
    thick = n.cyst_wall is CystWall.THICK
    multi = n.cyst_multilocular
    hits: list[Hit] = []
    if CystChange.WALL_GROWING in changes:
        hits.append((Category.C4B, "L-C5"))
    if CystChange.MORE_LOCULATION_OR_OPACITY in changes or (
        multi and CystChange.CYSTIC_COMPONENT_GROWING in changes
    ):
        hits.append((Category.C4B, "L-C6"))
    if CystChange.BECAME_MULTILOCULAR in changes:
        hits.append((Category.C4A, "L-C3"))
    if CystChange.CYSTIC_COMPONENT_GROWING in changes and thick and not multi:
        # physician to confirm (spec §6 T33): at follow-up L-C4 replaces L-C1 (R0 exception)
        hits.append((Category.C3, "L-C4"))
    if hits:
        return x.highest(hits)
    if multi:
        size: Hit = (Category.C4A, "L-C2")
    elif thick:
        size = (Category.C4A, "L-C1")
    elif n.cyst_wall is CystWall.THIN:
        x.not_categorized = True
        x.fired.append("L-C0")
        return None
    else:
        x.missing.append("cyst_wall")
        return None
    if x.evolution in _FOLLOW_UP or x.evolution is Evolution.SLOW_GROWING:
        return _stepped(x, size)
    return x.take(size)


# --- nodule and exam --------------------------------------------------------------------------


def _measure(
    notices: list[Notice], long_mm: float | None, short_mm: float | None, mean: float | None
) -> float | None:
    if long_mm is not None or short_mm is not None:
        if long_mm is None or short_mm is None:
            notices.append(Notice.MEAN_FROM_SINGLE_AXIS)
        return mean_diameter(long_mm, short_mm)
    return round_mm(mean) if mean is not None else None


def _resolve_evolution(
    x: _Nodule, mean: float | None, prior_mean: float | None
) -> GrowthCheck | None:
    n = x.n
    growth = None
    if mean is not None and prior_mean is not None:
        growth = growth_check(mean, prior_mean, x.exam.exam_date, n.prior_date, x.rules)
    elif n.volume_mm3 is not None and n.prior_volume_mm3 is not None:
        growth = growth_check_volume(
            n.volume_mm3, n.prior_volume_mm3, x.exam.exam_date, n.prior_date, x.rules
        )
    if growth is not None:
        notice = evolution_conflict(n.evolution, growth)
        if notice is not None:
            x.notices.append(notice)
    evo = n.evolution
    if evo is None:
        if growth is None:
            evo = Evolution.BASELINE
        elif growth.is_growth:
            evo = Evolution.GROWING
        else:
            evo = Evolution.STABLE  # R6 still applies to a size-range crossing
    if evo is Evolution.GROWING and growth is not None and growth.is_growth:
        x.fired.append("R5")
    if evo is Evolution.NEW_SOLID_COMPONENT and n.type is not NoduleType.PART_SOLID:
        x.notices.append(Notice.EVOLUTION_NOT_APPLICABLE)
        evo = Evolution.GROWING
    x.evolution = evo
    return growth


def assess_nodule(
    n: NoduleInput,
    exam: ExamInput | None = None,
    position: int = 1,
    rules: LungRadsRules = LUNGRADS_2022,
) -> NoduleAssessment:
    """Lung-RADS category of one nodule with the rules that fired."""
    exam = exam or ExamInput()
    notices: list[Notice] = []
    mean = _measure(notices, n.long_mm, n.short_mm, n.mean_mm)
    solid_mean = _measure(notices, n.solid_long_mm, n.solid_short_mm, n.solid_mean_mm)
    prior_mean = _measure([], n.prior_long_mm, n.prior_short_mm, n.prior_mean_mm)
    x = _Nodule(
        n=n,
        exam=exam,
        rules=rules,
        d=_Size(mean, n.volume_mm3),
        s=_Size(solid_mean, n.solid_volume_mm3),
        prior_d=_Size(prior_mean, n.prior_volume_mm3),
        prior_s=_Size(n.prior_solid_mean_mm, n.prior_solid_volume_mm3),
        notices=notices,
    )
    growth = _resolve_evolution(x, mean, prior_mean)
    category = _categorize(x)
    if category is None:
        status = (
            AssessmentStatus.NOT_CATEGORIZED if x.not_categorized else AssessmentStatus.INSUFFICIENT
        )
    else:
        status = AssessmentStatus.PROVISIONAL if x.provisional else AssessmentStatus.COMPLETE
    mismatch = _mismatch(n.stated_category, category, rules)
    if mismatch:
        x.notices.append(Notice.CATEGORY_MISMATCH)
    return NoduleAssessment(
        nodule_id=n.id,
        position=position,
        category=category,
        status=status,
        rules=x.fired,
        mean_mm=mean,
        solid_mean_mm=solid_mean,
        evolution=x.evolution,
        growth=growth,
        missing=x.missing,
        notices=x.notices,
        suggest_4x=_suggest_4x(x, category),
        category_mismatch=mismatch,
    )


def _mismatch(stated: Category | None, computed: Category | None, rules: LungRadsRules) -> bool:
    """R7: a dictated category that differs from the computed one.

    Nothing to compare without both. 4X dictated on a category 3-4B is the physician's
    upgrade (spec §4.3), not a mismatch.
    """
    if stated is None or computed is None or stated is computed:
        return False
    return not (stated is Category.C4X and computed in rules.four_x_eligible)


def _categorize(x: _Nodule) -> Category | None:
    n = x.n
    if n.type is NoduleType.BENIGN_CALCIFIED or n.calcification in BENIGN_CALCIFICATIONS:
        return x.take((Category.C1, "L-B1"))
    if n.type is NoduleType.FAT or n.fat:
        return x.take((Category.C1, "L-B2"))
    if n.type is NoduleType.SOLID:
        return _solid(x, x.d)
    if n.type is NoduleType.PART_SOLID:
        return _part_solid(x)
    if n.type is NoduleType.NON_SOLID:
        return _non_solid(x)
    if n.type is NoduleType.AIRWAY:
        return _airway(x)
    return _cyst(x)


def _suggest_4x(x: _Nodule, category: Category | None) -> bool:
    """4X suggestion (spec §4.3): category 3-4B with spiculation, nodes or another feature."""
    if category not in x.rules.four_x_eligible:
        return False
    return bool(x.n.margin is Margin.SPICULATED or x.exam.lymphadenopathy or x.n.extra_suspicion)


def _s_reasons(exam: ExamInput, rules: LungRadsRules) -> list[str]:
    reasons: list[str] = []
    if exam.s_findings:
        reasons.append("s_findings")
    if (
        exam.ascending_aorta_mm is not None
        and exam.ascending_aorta_mm >= rules.s_ascending_aorta_mm
    ):
        reasons.append("ascending_aorta")
    if (
        exam.pulmonary_artery_mm is not None
        and exam.pulmonary_artery_mm >= rules.s_pulmonary_artery_mm
    ):
        reasons.append("pulmonary_artery")
    if exam.coronary_calcification in rules.s_coronary_calcification:
        reasons.append("coronary_calcification")
    if exam.bones_suspicious:
        reasons.append("bones_suspicious")
    if exam.extrapulmonary_mass:
        reasons.append("extrapulmonary_mass")
    return reasons


def _vessel(size_mm: float | None, dilated: float, aneurysm: float | None) -> VesselSize | None:
    if size_mm is None:
        return None
    if aneurysm is not None and size_mm >= aneurysm:
        return VesselSize.ANEURYSM
    return VesselSize.DILATED if size_mm >= dilated else VesselSize.NORMAL


def uspstf_eligibility(
    exam: ExamInput, rules: LungRadsRules = LUNGRADS_2022
) -> tuple[bool | None, list[str]]:
    """USPSTF 2021 screening eligibility (spec §2).

    Age 50-80, >= 20 pack-years, and smoking now or quit within 15 years. A failed criterion
    decides; otherwise missing data gives None with the missing fields.
    """
    low, high = rules.uspstf_age
    status = exam.smoking_status
    quit_too_long = (
        status is SmokingStatus.FORMER
        and exam.years_since_quit is not None
        and exam.years_since_quit > rules.uspstf_years_since_quit
    )
    if (
        (exam.age is not None and not low <= exam.age <= high)
        or status is SmokingStatus.NEVER
        or (exam.pack_years is not None and exam.pack_years < rules.uspstf_pack_years)
        or quit_too_long
    ):
        return False, []
    missing = [
        name
        for name, value in (
            ("age", exam.age),
            ("smoking_status", status),
            ("pack_years", exam.pack_years),
        )
        if value is None
    ]
    if status is SmokingStatus.FORMER and exam.years_since_quit is None:
        missing.append("years_since_quit")
    return (None, missing) if missing else (True, [])


def _nodule_count(exam: ExamInput, notices: list[Notice]) -> NoduleCount:
    described = len(exam.nodules)
    if described == 0:
        counted = NoduleCount.NONE
    elif described == 1:
        counted = NoduleCount.SINGLE
    else:
        counted = NoduleCount.LT10 if described < 10 else NoduleCount.GT10
    dictated = exam.nodule_count
    if dictated is None:
        return counted
    order = list(NoduleCount)
    if order.index(dictated) < order.index(counted):
        notices.append(Notice.NODULE_COUNT_MISMATCH)
    return dictated


def _add_months(start: date, months: int) -> date:
    """Same day `months` later; the last day of the month when that day does not exist."""
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def _follow_up_window(
    recommendation: RecommendationKey, exam_date: date | None, rules: LungRadsRules
) -> FollowUpWindow | None:
    """Next low-dose CT, counted from this exam (ACR note 2)."""
    months = rules.follow_up_months.get(recommendation)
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
    """Spec §4.4: at 4A-4X, PET/CT may be considered for a solid nodule or solid part >= 8 mm."""
    if category not in _PET_CT_CATEGORIES:
        return False
    for n, a in zip(exam.nodules, nodules, strict=True):
        if n.type is NoduleType.SOLID:
            size = _Size(a.mean_mm, n.volume_mm3)
        elif n.type is NoduleType.PART_SOLID:
            size = _Size(a.solid_mean_mm, n.solid_volume_mm3)
        else:
            continue
        if size.known and size.at_least(SUSPICIOUS, rules):
            return True
    return False


def _zero_reasons(exam: ExamInput) -> list[ZeroReason]:
    reasons: list[ZeroReason] = []
    if exam.comparison_pending:
        reasons.append(ZeroReason.COMPARISON_PENDING)
    if not exam.fully_evaluable:
        reasons.append(ZeroReason.NOT_FULLY_EVALUABLE)
    if exam.infectious_suspected:
        reasons.append(ZeroReason.INFECTIOUS_SUSPECTED)
    return reasons


def recommendation_for(
    category: Category,
    nodules: list[NoduleAssessment] | None = None,
    rules: LungRadsRules = LUNGRADS_2022,
) -> RecommendationKey:
    """Recommendation of a non-zero category; a 4B made only of airway nodules is a referral."""
    if category is Category.C4B and nodules:
        at_4b = [a for a in nodules if a.category is Category.C4B]
        if at_4b and all("L-A3" in a.rules for a in at_4b):
            return RecommendationKey.AIRWAY_REFERRAL
    return rules.recommendations[category]


def assess_exam(exam: ExamInput, rules: LungRadsRules = LUNGRADS_2022) -> ExamAssessment:
    """Exam category: R3 known cancer, else R1 maximum over nodules with R2 category 0."""
    notices: list[Notice] = []
    eligible, eligible_missing = uspstf_eligibility(exam, rules)
    nodule_count = _nodule_count(exam, notices)
    not_applicable = ExamAssessment(
        rules_version=rules.rules_version,
        applicable=False,
        category=None,
        nodule_category=None,
        rules=["R3"],
        recommendation=RecommendationKey.NOT_APPLICABLE,
        notices=notices,
        nodule_count=nodule_count,
        uspstf_eligible=eligible,
        uspstf_missing=eligible_missing,
        ascending_aorta=_vessel(
            exam.ascending_aorta_mm, rules.s_ascending_aorta_mm, rules.aorta_aneurysm_mm
        ),
        pulmonary_artery=_vessel(exam.pulmonary_artery_mm, rules.s_pulmonary_artery_mm, None),
    )
    if exam.purpose is ExamPurpose.KNOWN_CANCER:
        return not_applicable
    nodules = [assess_nodule(n, exam, i, rules) for i, n in enumerate(exam.nodules, start=1)]
    categories = [a.category for a in nodules if a.category is not None]
    nodule_category = max(categories, key=rules.rank, default=Category.C1)
    zero = _zero_reasons(exam)
    if zero:
        # physician to confirm (spec §4 R2): category 0 wins over every other category
        category, fired = Category.C0, ["R1", "R2"]
        recommendation = rules.zero_recommendations[zero[0]]
    else:
        category, fired = nodule_category, ["R1"]
        recommendation = recommendation_for(nodule_category, nodules, rules)
    s_reasons = _s_reasons(exam, rules)
    mismatch = _mismatch(exam.stated_category, category, rules)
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
            "complete": all(
                a.status in (AssessmentStatus.COMPLETE, AssessmentStatus.NOT_CATEGORIZED)
                for a in nodules
            ),
            "suggest_4x": any(a.suggest_4x for a in nodules),
            "suggest_s": bool(s_reasons),
            "s_reasons": s_reasons,
            "notices": notices,
            "category_mismatch": mismatch,
            "consider_pet_ct": _consider_pet_ct(category, exam, nodules, rules),
            "follow_up": _follow_up_window(recommendation, exam.exam_date, rules),
        }
    )
