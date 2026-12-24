"""The Lung-RADS result the physician sees: printed category, recommendation, suggestions.

The engine computes the category from the values (``assess.assess_exam``). The exam category the
physician reads (``impression.category``) is printed once confirmed, like a confirmed TI-RADS
level; while it is only heard in the dictation it is compared, never printed (owner decision
4, 2026-12-09). Category 0 for infection, 4X and S stay suggestions (decision 5). The
recommendation text is the ontology's management text of the printed category (decision 3).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.domain.lungrads.assess import follow_up_window, recommendation_for
from app.domain.lungrads.layout import CATEGORY_PATH, S_PATH
from app.domain.lungrads.models import (
    AssessmentStatus,
    Category,
    ExamAssessment,
    ExamInput,
    NoduleAssessment,
    RecommendationKey,
    RuleId,
)
from app.domain.lungrads.rules import LungRadsRules
from app.forms.ontology import PackCategory
from app.schemas.findings import FieldState, FieldStatus
from app.schemas.lungrads import LungFollowUp, LungRadsView, NoduleLungRads

_DONE = (AssessmentStatus.COMPLETE, AssessmentStatus.NOT_CATEGORIZED)


@dataclass(frozen=True)
class LungResult:
    """The exam view and one view per nodule id."""

    exam: LungRadsView
    nodules: dict[int, NoduleLungRads]


def lesion_path(nodule_id: str | None, key: str) -> str:
    """Concrete path of a field the engine names by its ontology key (``nodule.size``)."""
    if key.startswith("nodule.") and nodule_id is not None and nodule_id.isdigit():
        return f"nodules.{nodule_id}.{key.removeprefix('nodule.')}"
    return key


def _missing(a: NoduleAssessment, fields: Mapping[str, FieldState], comparison: bool) -> list[str]:
    """What the table still needs; an unsaid evolution counts unless there is no prior exam.

    Without a prior exam the engine reads an unsaid evolution as baseline (inference I01). A
    nodule that is gone needs neither.
    """
    out = [lesion_path(a.nodule_id, key) for key in a.missing]
    asked = comparison and RuleId.N1_RESOLVED not in a.rules
    if a.nodule_id is not None and a.nodule_id.isdigit() and asked:
        path = f"nodules.{a.nodule_id}.evolution"
        st = fields.get(path)
        if (st is None or st.value is None) and path not in out:
            out.append(path)
    return out


def physician_category(fields: Mapping[str, FieldState]) -> tuple[Category | None, bool]:
    """The exam category the physician read, and whether it is confirmed."""
    st = fields.get(CATEGORY_PATH)
    if st is None or not isinstance(st.value, str):
        return None, False
    try:
        stated = Category(st.value)
    except ValueError:
        return None, False
    return stated, st.status is FieldStatus.CONFIRMED


def _follow_up(window: object) -> LungFollowUp | None:
    if window is None:
        return None
    return LungFollowUp.model_validate(window, from_attributes=True)


def lung_view(
    assessment: ExamAssessment,
    fields: Mapping[str, FieldState],
    nodule_ids: Sequence[int],
    categories: Mapping[str, PackCategory],
    rules: LungRadsRules,
    exam_date: date | None,
    exam: ExamInput | None = None,
) -> LungResult:
    """Build the API views from the engine's assessment and the effective values."""
    no_prior = (fields.get("exam.comparison") or _NONE).value == "none"
    nodules: dict[int, NoduleLungRads] = {}
    missing: list[str] = []
    for a in assessment.nodules:
        lost = _missing(a, fields, comparison=not no_prior)
        missing.extend(p for p in lost if p not in missing)
        if a.nodule_id is not None and a.nodule_id.isdigit() and int(a.nodule_id) in nodule_ids:
            nodules[int(a.nodule_id)] = NoduleLungRads(
                category=a.category.value if a.category else None,
                mean_diameter_mm=a.mean_diameter_mm,
                complete=a.status in _DONE and not lost,
                rules=[r.value for r in a.rules],
                missing=lost,
                suggest_4x=a.suggest_4x,
            )
    count = fields.get("lungs.nodule_count")
    if not nodule_ids and (count is None or count.value is None):
        missing.append("lungs.nodule_count")  # "no nodule" must be said, not assumed
    s_value = (fields.get(S_PATH) or _NONE).value is True
    s_reasons = [r for r in assessment.s_reasons if r != S_PATH]
    complete = assessment.applicable and assessment.complete and not missing
    return LungResult(
        exam=_exam_view(
            assessment, fields, categories, rules, exam_date, complete, missing, exam
        ).model_copy(
            update={
                "s": s_value,
                "suggest_s": bool(s_reasons) and not s_value,
                "s_reasons": s_reasons,
            }
        ),
        nodules=nodules,
    )


_NONE = FieldState(path="", value=None, status=FieldStatus.MISSING)


def _exam_view(
    assessment: ExamAssessment,
    fields: Mapping[str, FieldState],
    categories: Mapping[str, PackCategory],
    rules: LungRadsRules,
    exam_date: date | None,
    complete: bool,
    missing: list[str],
    exam: ExamInput | None,
) -> LungRadsView:
    computed = assessment.category
    stated, confirmed = physician_category(fields)
    category = computed
    source: Literal["computed", "physician"] = "computed"
    recommendation: RecommendationKey | None = assessment.recommendation
    window = assessment.follow_up
    if assessment.applicable and confirmed and stated is not None:
        if stated is not computed or not complete:
            category, source = stated, "physician"
        if stated is not computed:
            recommendation = _recommendation(stated, assessment, rules, exam)
            window = follow_up_window(recommendation, exam_date, rules)
    printed = categories.get(category.value) if category else None
    notices = list(dict.fromkeys(n.value for n in assessment.notices))
    for a in assessment.nodules:
        notices.extend(n.value for n in a.notices if n.value not in notices)
    rules_fired = [r.value for r in assessment.rules]
    for a in assessment.nodules:
        rules_fired.extend(r.value for r in a.rules if r.value not in rules_fired)
    zero = [z.value for z in [*assessment.zero_reasons, *assessment.suggested_zero_reasons]]
    management = printed.management if printed else None
    if printed and recommendation:
        management = printed.managements.get(recommendation.value, printed.management)
    return LungRadsView(
        applicable=assessment.applicable,
        category=category.value if category and assessment.applicable else None,
        computed_category=computed.value if computed else None,
        category_source=source if assessment.applicable and category else None,
        s=False,
        complete=complete,
        recommendation=recommendation.value if recommendation else None,
        recommendation_text=" ".join(management.split()) if management is not None else None,
        follow_up=_follow_up(window),
        suggest_0=assessment.suggest_0,
        zero_reasons=zero,
        suggest_s=False,
        s_reasons=[],
        missing=missing,
        notices=notices,
        rules=rules_fired,
        rules_version=assessment.rules_version,
        consider_pet_ct=assessment.consider_pet_ct,
        suggest_4x=assessment.suggest_4x,
        follow_up_type=assessment.follow_up_type.value if assessment.follow_up_type else None,
        follow_up_type_derived=assessment.follow_up_type_derived,
        awaiting_review=[
            r.value
            for r in assessment.awaiting_review
            if r is RuleId.P6 or (source == "computed" and category is not None)
        ],
    )


def _recommendation(
    category: Category,
    assessment: ExamAssessment,
    rules: LungRadsRules,
    exam: ExamInput | None,
) -> RecommendationKey:
    """Recommendation of a category the physician set."""
    if category is Category.C0:
        if assessment.zero_reasons:
            return rules.zero_recommendations[assessment.zero_reasons[0]]
        if assessment.suggested_recommendation is not None:
            return assessment.suggested_recommendation
        return RecommendationKey.COMPARISON_PRIOR
    return recommendation_for(category, assessment.nodules, rules, exam)
