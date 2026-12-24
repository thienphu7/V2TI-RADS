"""What the categories of both Lung-RADS versions are built on: sizes, growth, stepping.

`assess.py` prepares a `LesionState` and asks the `Table` of the rule set's version for its category
(`table_2022.py`, `table_2026.py`; ADR 0015). Rows two versions share word for word are here.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_DOWN, ROUND_HALF_UP, Decimal

from app.domain.lungrads.models import (
    Attenuation,
    Category,
    Dims,
    Evolution,
    ExamInput,
    FollowUpType,
    GrowthCheck,
    GrowthUnit,
    NoduleAssessment,
    NoduleInput,
    Notice,
    RecommendationKey,
    RuleId,
    ZeroReason,
)
from app.domain.lungrads.rules import D4, D6, D8, LUNGRADS_2022, LungRadsRules

Hit = tuple[Category, RuleId]  # a matching table row: its category and rule id
# stepped management: prior category -> the exam the ACR steps at, and the row it steps to
Steps = Mapping[Category, tuple[FollowUpType, Hit]]

COMPONENT_CHANGE = frozenset({Evolution.NEW, Evolution.GROWING})
SMALLER_OR_STABLE = frozenset({Evolution.STABLE, Evolution.DECREASING})

# ontology field keys named in `missing`
MEAN = "nodule.mean_diameter_mm"
SOLID_COMPONENT = "nodule.solid_component_mm"


# --- measuring --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Rounding:
    """How a version reads a measurement: to 0.1 mm (v2022) or whole millimetres (v2026)."""

    unit: str  # the smallest step, as a decimal
    half: str = ROUND_HALF_UP
    axes: bool = False  # round each axis too, before the mean

    def mm(self, value: float) -> float:
        """One measurement as this version reads it."""
        return float(Decimal(repr(value)).quantize(Decimal(self.unit), rounding=self.half))

    def mean(self, dims: Dims) -> float:
        """Mean diameter = (long + short) / 2; a single axis is used as is."""
        axes = [v for v in (dims.long_mm, dims.short_mm) if v is not None]
        if self.axes:
            axes = [self.mm(v) for v in axes]
        return self.mm(sum(axes) / len(axes))


TENTH = Rounding("0.1")
WHOLE_HALF_UP = Rounding("1", ROUND_HALF_UP, axes=True)
WHOLE_HALF_DOWN = Rounding("1", ROUND_HALF_DOWN, axes=True)


def round_mm(value: float) -> float:
    """Round to one decimal, halves up (6.25 -> 6.3), as the physician reads it."""
    return TENTH.mm(value)


def mean_diameter(long_mm: float | None, short_mm: float | None) -> float | None:
    """Mean diameter = (long + short) / 2 rounded to one decimal (ACR v2022 note 4).

    With a single axis that axis is used as is (the caller reminds the physician).
    """
    first, second = (long_mm, short_mm) if long_mm is not None else (short_mm, None)
    return TENTH.mean(Dims(long_mm=first, short_mm=second)) if first is not None else None


# --- growth -----------------------------------------------------------------------------------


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
    exceeds = delta >= threshold if rules.growth_inclusive else delta > threshold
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
    """Growth of a mean diameter within 12 months: > 1.5 mm in v2022, >= 2 mm in v2026."""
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
    if rules.growth_mm3 is None:
        raise ValueError(f"{rules.rules_version} has no growth by volume")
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
class Size:
    """A size as read: mean diameter (preferred) or volume (ACR note 4)."""

    mm: float | None
    mm3: float | None = None

    @property
    def known(self) -> bool:
        """Whether there is anything to compare with a threshold."""
        return self.mm is not None or self.mm3 is not None

    def at_least(self, key: str, rules: LungRadsRules) -> bool:
        """Whether the size reaches the named threshold."""
        threshold = rules.threshold(key)
        if self.mm is not None:
            return self.mm >= threshold.mm
        if self.mm3 is not None and threshold.mm3 is not None:
            return self.mm3 >= threshold.mm3
        raise ValueError("size not measured")


@dataclass
class LesionState:
    """Working state of one lesion while it is categorized."""

    n: NoduleInput
    exam: ExamInput
    rules: LungRadsRules
    d: Size
    s: Size
    prior_d: Size
    prior_s: Size
    attenuation: Attenuation | None = None
    evolution: Evolution = Evolution.BASELINE
    solid_evolution: Evolution | None = None
    fired: list[RuleId] = field(default_factory=list)
    notices: list[Notice] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    provisional: bool = False
    not_categorized: bool = False

    def ge(self, size: Size, key: str) -> bool:
        """Whether a size of this lesion reaches the named threshold."""
        return size.at_least(key, self.rules)

    def take(self, hit: Hit) -> Category:
        """Fire a row and return its category."""
        self.fired.append(hit[1])
        return hit[0]

    def highest(self, hits: list[Hit]) -> Category:
        """Every matching row fires; the highest category wins."""
        self.fired.extend(rule for _, rule in hits)
        return max((c for c, _ in hits), key=self.rules.rank)

    def need(self, size: Size, name: str) -> bool:
        """Whether a size is known; when not, its field is named as missing."""
        if not size.known:
            self.missing.append(name)
        return size.known


@dataclass(frozen=True)
class ZeroCheck:
    """Reasons that set category 0, reasons that only suggest it, and a reminder."""

    sets: list[ZeroReason]
    suggests: list[ZeroReason]
    notices: list[Notice]


@dataclass(frozen=True)
class Table:
    """What one Lung-RADS version decides for itself."""

    # ways to read a measurement; with more than one, the higher category is shown (P8)
    readings: tuple[Rounding, ...]
    categorize: Callable[[LesionState], Category | None]
    zero: Callable[[ExamInput, Sequence[NoduleAssessment], LungRadsRules], ZeroCheck]
    recommend: Callable[
        [Category, Sequence[NoduleAssessment], ExamInput, LungRadsRules], RecommendationKey
    ]
    pet_ct: frozenset[Category]  # categories at which PET/CT may be considered
    # rules under the category of a lesion that wait for a physician (P6, P7 are of the exam)
    proposed: frozenset[RuleId]


# --- part-solid rows the versions share -------------------------------------------------------


def part_solid_size(x: LesionState, d: Size, s: Size) -> Hit | None:
    """Baseline rows of a part-solid nodule; None when the solid component is needed."""
    if not x.ge(d, D6):
        return Category.C2, RuleId.N2_PART_SOLID_BASELINE
    if not s.known:
        return None
    if x.ge(s, D8):
        return Category.C4B, RuleId.N4B_PART_SOLID_BASELINE
    if x.ge(s, D6):
        return Category.C4A, RuleId.N4A_PART_SOLID_BASELINE
    return Category.C3, RuleId.N3_PART_SOLID_BASELINE


def new_part_solid(x: LesionState) -> Category | None:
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
        x.missing.append(SOLID_COMPONENT)
        x.notices.append(Notice.SOLID_COMPONENT_NOT_MEASURED)
        x.provisional = True
    else:
        x.missing.append(SOLID_COMPONENT)
        return None
    return x.highest(hits)


# --- follow-up: size-range crossing and stepped management ------------------------------------


def crossed(x: LesionState, size: Hit, prior_size: Hit | None) -> bool:
    """Whether the nodule moved into a higher size range than it had."""
    return prior_size is not None and x.rules.rank(size[0]) > x.rules.rank(prior_size[0])


def follow_up(x: LesionState, size: Hit, prior_size: Hit | None, steps: Steps) -> Category:
    """Stable or smaller nodule: the size row if it crossed into a higher size range, else steps.

    ACR note 5 (v2026: note 3): the size thresholds apply when a nodule crosses into a higher
    size range, even without meeting the definition of growth.
    """
    if crossed(x, size, prior_size):
        return x.take(size)
    return stepped(x, size, RuleId.P1, steps)


def stepped(x: LesionState, size: Hit, proposal: RuleId, steps: Steps) -> Category:
    """Stepped management of a stable lesion by its prior category.

    `proposal` fires where the ACR has no row: P1 for a nodule, P4 for a cyst.
    """
    n, exam = x.n, x.exam
    prior = n.prior_category or exam.prior_category
    kind = n.follow_up_type or exam.follow_up_type
    step = steps.get(prior) if prior else None
    if step is not None and kind is None:
        x.notices.append(Notice.STEP_INTERVAL_UNKNOWN)
    if step is not None and kind in (None, step[0]):
        category, rule = step[1]
        # the ontology rows are for nodules; a cyst above category 3 steps down under P4
        cyst = proposal is not RuleId.P1 and prior is not Category.C3
        return x.take((category, proposal if cyst else rule))
    # P1 / P4, physician to confirm (formerly L-F4..L-F6 of the review spec)
    x.fired.append(proposal)
    if prior is Category.C2:
        return Category.C2
    if prior is Category.C0 and kind is FollowUpType.FU_1_3M:
        # the 1-3 month repeat after a category 0 is categorized as a first reading
        return size[0]
    if prior is None:
        x.notices.append(Notice.PRIOR_CATEGORY_UNKNOWN)
    # one step below the size category ...
    lower = x.rules.step_down.get(size[0], size[0])
    if step is not None:
        # ... and, at another interval than the ACR step's, never lower than that step
        x.notices.append(Notice.STEP_OTHER_INTERVAL)
        return max(lower, step[1][0], key=x.rules.rank)
    return lower
