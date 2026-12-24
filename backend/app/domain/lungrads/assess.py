"""Lung-RADS category of each lesion and of the exam, by the version of the rule set.

This module holds what the versions share: measurements, growth against the prior exam, the exam
category, the suggestions. The rows come from the version's table (`table_2022.py`,
`table_2026.py`; ADR 0015). Rule ids are the pack ontology's `assessment` block. A lesion keeps the
highest category of the rows it matches; the exam takes the highest lesion category (note 1)
unless an exam rule sets 0. 4X and S are only suggested; the physician decides.
"""

import calendar
from collections.abc import Sequence
from datetime import date

from app.domain.lungrads.lesion import (
    LesionState,
    Rounding,
    Size,
    Table,
    evolution_conflict,
    growth_check,
    growth_check_volume,
    mean_diameter,
)
from app.domain.lungrads.models import (
    AssessmentStatus,
    Attenuation,
    BonesStatus,
    Category,
    Evolution,
    ExamAssessment,
    ExamInput,
    FollowUpWindow,
    GrowthCheck,
    Lesion,
    LymphNodes,
    Margin,
    NoduleAssessment,
    NoduleCount,
    NoduleInput,
    Notice,
    RecommendationKey,
    RuleId,
    SmokingStatus,
    VesselSize,
    ZeroReason,
)
from app.domain.lungrads.rules import (
    LUNGRADS_2022,
    LUNGRADS_2026,
    PET_CT_SOLID,
    LungRadsOntologyError,
    LungRadsRules,
)
from app.domain.lungrads.table_2022 import TABLE_2022
from app.domain.lungrads.table_2026 import TABLE_2026

__all__ = [
    "assess_exam",
    "assess_nodule",
    "evolution_conflict",
    "follow_up_window",
    "growth_check",
    "growth_check_volume",
    "mean_diameter",
    "recommendation_for",
    "uspstf_eligibility",
]

_TABLES = {
    LUNGRADS_2022.rules_version: TABLE_2022,
    LUNGRADS_2026.rules_version: TABLE_2026,
}


def _table(rules: LungRadsRules) -> Table:
    table = _TABLES.get(rules.rules_version)
    if table is None:
        raise LungRadsOntologyError(f"no category table for `{rules.rules_version}`")
    return table


# --- lesion and exam --------------------------------------------------------------------------


def _measured_growth(current: Size, prior: Size, x: LesionState) -> GrowthCheck | None:
    dates = x.exam.exam_date, x.exam.comparison_date
    if current.mm is not None and prior.mm is not None:
        return growth_check(current.mm, prior.mm, *dates, x.rules)
    if current.mm3 is not None and prior.mm3 is not None:
        return growth_check_volume(current.mm3, prior.mm3, *dates, x.rules)
    return None


def _resolve_evolution(x: LesionState) -> tuple[GrowthCheck | None, Notice | None]:
    n, notice = x.n, None
    growth = _measured_growth(x.d, x.prior_d, x)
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
            evo = Evolution.STABLE  # a size-range crossing still applies
    x.evolution = evo
    return growth, notice


def _solid_growth(x: LesionState) -> tuple[GrowthCheck | None, Notice | None]:
    """Growth of the solid component; sets the evolution the part-solid rows read.

    What was said of the nodule speaks for its component too: against it, measured growth is
    only reminded. With nothing said, growth within 12 months counts, as it does for a nodule.
    """
    n = x.n
    x.solid_evolution = n.solid_component_evolution
    if n.attenuation is not Attenuation.PART_SOLID:
        return None, None
    growth = _measured_growth(x.s, x.prior_s, x)
    if growth is None:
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


def _read_lesion(
    n: NoduleInput, exam: ExamInput, rules: LungRadsRules, table: Table, rounding: Rounding
) -> tuple[LesionState, NoduleAssessment]:
    """The lesion under one way of reading its measurements."""

    def mm(value: float | None) -> float | None:
        return rounding.mm(value) if value is not None else None

    def size(mean: float | None, volume: float | None) -> Size:
        return Size(mean, volume if rules.growth_mm3 is not None else None)

    mean = rounding.mean(n.size) if n.size is not None else mm(n.mean_diameter_mm)
    solid_mean = mm(n.solid_component_mm)
    prior_mean = rounding.mean(n.prior_size) if n.prior_size is not None else None
    one_axis = n.size is not None and n.size.short_mm is None
    x = LesionState(
        n=n,
        exam=exam,
        rules=rules,
        d=size(mean, n.volume_mm3),
        s=size(solid_mean, n.solid_component_volume_mm3),
        prior_d=size(prior_mean, n.prior_volume_mm3),
        prior_s=size(mm(n.prior_solid_component_mm), n.prior_solid_component_volume_mm3),
        notices=[Notice.MEAN_FROM_SINGLE_AXIS] if one_axis else [],
    )
    is_cyst = n.lesion is Lesion.CYST
    growth, growth_notice = (None, None) if is_cyst else _resolve_evolution(x)
    solid_growth, solid_notice = _solid_growth(x)
    category = table.categorize(x)
    if category is None:
        status = (
            AssessmentStatus.NOT_CATEGORIZED if x.not_categorized else AssessmentStatus.INSUFFICIENT
        )
    else:
        status = AssessmentStatus.PROVISIONAL if x.provisional else AssessmentStatus.COMPLETE
    return x, NoduleAssessment(
        nodule_id=n.id,
        position=1,
        category=category,
        status=status,
        mean_diameter_mm=mean,
        solid_component_mm=solid_mean,
        evolution=None if is_cyst else x.evolution,
        growth=growth,
        growth_notice=growth_notice,
        solid_growth=solid_growth,
        solid_growth_notice=solid_notice,
        missing=x.missing,
    )


def assess_nodule(
    n: NoduleInput,
    exam: ExamInput | None = None,
    position: int = 1,
    rules: LungRadsRules = LUNGRADS_2022,
) -> NoduleAssessment:
    """Category of one lesion with the rules that fired.

    A version with more than one way to read a measurement (v2026: ACR does not say how to round a
    half millimetre) is computed each way. The higher category is kept, under P8 when they
    differ; a way that still needs a measurement counts as the highest, so that it is asked for.
    """
    exam = exam or ExamInput()
    table = _table(rules)

    def height(read: tuple[LesionState, NoduleAssessment]) -> int:
        category = read[1].category
        return len(rules.category_order) if category is None else rules.rank(category)

    read = [_read_lesion(n, exam, rules, table, rounding) for rounding in table.readings]
    x, a = max(read, key=height)  # the first way wins a tie
    if len({other.category for _, other in read}) > 1:
        x.fired.append(RuleId.P8)
    mismatch = _mismatch(n.physician_category, a.category, rules)
    if mismatch:
        x.notices.append(Notice.CATEGORY_MISMATCH)
    suggest_4x = _suggest_4x(x, a.category)
    if suggest_4x:
        x.fired.append(RuleId.X_4X)
    return a.model_copy(
        update={
            "position": position,
            "rules": x.fired,
            "notices": x.notices,
            "suggest_4x": suggest_4x,
            "category_mismatch": mismatch,
        }
    )


def _mismatch(stated: Category | None, computed: Category | None, rules: LungRadsRules) -> bool:
    """A category the physician said that differs from the computed one.

    Nothing to compare without both. 4X said on a category 3-4B is the physician's upgrade
    (X-4X), not a mismatch.
    """
    if stated is None or computed is None or stated is computed:
        return False
    return not (stated is Category.C4X and computed in rules.four_x_eligible)


def _suggest_4x(x: LesionState, category: Category | None) -> bool:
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


def _awaiting_review(
    category: Category | None,
    zero: Sequence[ZeroReason],
    nodules: list[NoduleAssessment],
    s_reasons: list[str],
    rules: LungRadsRules,
    proposed: frozenset[RuleId],
) -> list[RuleId]:
    """Proposed rules the result rests on: under the deciding lesion, category 0, S."""
    found: list[RuleId] = []
    if zero:
        if any(a.category and rules.rank(a.category) > rules.rank(Category.C2) for a in nodules):
            found.append(RuleId.P7)
    else:
        for a in nodules:
            decides = a.category is category or (a.category is None and category is Category.C1)
            found += [r for r in a.rules if decides and r in proposed and r not in found]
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


def _consider_pet_ct(
    category: Category | None,
    exam: ExamInput,
    nodules: list[NoduleAssessment],
    rules: LungRadsRules,
    at: frozenset[Category],
) -> bool:
    """PET/CT may be considered for a solid nodule or component >= 8 mm, unless it was negative."""
    if category not in at:
        return False
    for n, a in zip(exam.nodules, nodules, strict=True):
        if n.lesion is not Lesion.NODULE or n.pet_ct_negative:
            continue
        if n.attenuation is Attenuation.SOLID:
            size = Size(a.mean_diameter_mm, n.volume_mm3)
        elif n.attenuation is Attenuation.PART_SOLID:
            size = Size(a.solid_component_mm, n.solid_component_volume_mm3)
        else:
            continue
        if size.known and size.at_least(PET_CT_SOLID, rules):
            return True
    return False


_ZERO_RULES = {
    ZeroReason.COMPARISON_PENDING: RuleId.E0_PRIOR,
    ZeroReason.NOT_FULLY_EVALUABLE: RuleId.E0_NOT_EVALUABLE,
    ZeroReason.INFECTION: RuleId.E0_INFECTION,
    ZeroReason.CONSOLIDATION: RuleId.E0_CONSOLIDATION,
}


def recommendation_for(
    category: Category,
    nodules: Sequence[NoduleAssessment] = (),
    rules: LungRadsRules = LUNGRADS_2022,
    exam: ExamInput | None = None,
) -> RecommendationKey:
    """Recommendation of a non-zero category; `nodules` are those of `exam`, in its order."""
    return _table(rules).recommend(category, nodules, exam or ExamInput(), rules)


def assess_exam(exam: ExamInput, rules: LungRadsRules = LUNGRADS_2022) -> ExamAssessment:
    """Exam category: not applicable for a known cancer, else the highest lesion or 0.

    Category 0 is set while the prior CT is located or the lungs cannot be fully evaluated; for
    findings suggesting infection or inflammation it is only suggested (`suggest_0`).
    """
    table = _table(rules)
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
        return not_applicable  # `not_applicable_when` (ACR note 16; v2026: 9)
    nodules = [assess_nodule(n, exam, i, rules) for i, n in enumerate(exam.nodules, start=1)]
    categories = [a.category for a in nodules if a.category is not None]
    # nodules were said but none is described: "no nodule" (category 1) would be wrong
    undescribed = Notice.NODULES_NOT_DESCRIBED in notices
    nodule_category = max(categories, key=rules.rank, default=None if undescribed else Category.C1)
    check = table.zero(exam, nodules, rules)
    zero, notices = check.sets, [*notices, *check.notices]
    fired = [_ZERO_RULES[reason] for reason in [*zero, *check.suggests]]
    if (
        nodule_count is NoduleCount.NONE
        and not categories
        and not any(n.lesion is Lesion.NODULE for n in exam.nodules)
    ):
        fired.append(RuleId.E1_NO_NODULES)
    category: Category | None
    recommendation: RecommendationKey | None
    if zero:
        # physician to confirm (proposal P7): category 0 wins over every other category
        category = Category.C0
        recommendation = rules.zero_recommendations[zero[0]]
    else:
        category = nodule_category
        recommendation = (
            recommendation_for(nodule_category, nodules, rules, exam) if nodule_category else None
        )
    if (
        exam.lungs_chronic_nodular_disease
        and category not in (None, Category.C0)
        and rules.rank(category) > rules.rank(Category.C2)
    ):
        notices.append(Notice.CHRONIC_NODULAR_DISEASE)
    suggests = check.suggests if category is not Category.C0 else []
    suggested = rules.zero_recommendations[suggests[0]] if suggests else None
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
            "suggest_0": bool(suggests),
            "suggested_zero_reasons": suggests,
            "suggested_recommendation": suggested,
            "suggested_follow_up": (
                _follow_up_window(suggested, exam.exam_date, rules) if suggested else None
            ),
            "suggest_4x": any(a.suggest_4x for a in nodules),
            "suggest_s": bool(s_reasons),
            "s_reasons": s_reasons,
            "awaiting_review": _awaiting_review(
                category, zero, nodules, s_reasons, rules, table.proposed
            ),
            "notices": notices,
            "category_mismatch": mismatch,
            "consider_pet_ct": _consider_pet_ct(category, exam, nodules, rules, table.pet_ct),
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
