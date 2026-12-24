"""ACR TI-RADS points, level and management recommendation for one nodule.

Points are derived only from the effective features (physician-confirmed or suggested from
dictation). A TI-RADS level the physician has confirmed reading becomes the reported level
(``with_physician_level``); the points-based level is kept alongside for comparison.
"""

from dataclasses import dataclass, replace

from app.domain.common.text import format_number
from app.domain.tirads.rules import TiradsRules
from app.forms.tirads import get_ontology
from app.messages.vi import FIELD_LABELS, RECOMMENDATION_TEXT
from app.schemas.assessment import (
    NoduleAssessment,
    Points,
    Recommendation,
    RecommendationAction,
    TrStatus,
)

# the five ACR categories, in report order (ontology scoring.categories)
CATEGORIES: tuple[str, ...] = get_ontology().scoring.categories


@dataclass(frozen=True)
class NoduleFeatures:
    """Effective ACR features of one nodule; None = not described."""

    composition: str | None = None
    echogenicity: str | None = None
    shape: str | None = None
    margin: str | None = None
    echogenic_foci: tuple[str, ...] | None = None
    dimensions_mm: tuple[float, ...] = ()
    predominant: str | None = None  # solid / cystic part of a mixed nodule
    locations: frozenset[str] = frozenset()  # "isthmus", "subcapsular"


def location_tags(
    lobe: str | None, detail: str | None, margin: str | None = None
) -> frozenset[str]:
    """Locations the FNA rules look at: at the isthmus, against the capsule ("sát bao").

    Department convention: extra-thyroidal extension breaks the capsule, so such a nodule is
    also against the capsule.
    """
    tags = set()
    if lobe == "isthmus":
        tags.add("isthmus")
    if (detail and "bao" in detail.lower()) or margin == "extrathyroidal_extension":
        tags.add("subcapsular")
    return frozenset(tags)


def max_dimension(dimensions_mm: tuple[float, ...]) -> float | None:
    """Largest dimension, used for the FNA / follow-up thresholds."""
    return max(dimensions_mm) if dimensions_mm else None


def _category_points(features: NoduleFeatures, rules: TiradsRules) -> dict[str, int | None]:
    table = rules.points
    out: dict[str, int | None] = {}
    for cat in ("composition", "echogenicity", "shape", "margin"):
        value: str | None = getattr(features, cat)
        out[cat] = table[cat].get(value) if value is not None else None
    if features.echogenic_foci:
        foci = [table["echogenic_foci"].get(v, 0) for v in features.echogenic_foci]
        out["echogenic_foci"] = sum(foci) if rules.echogenic_foci_additive else max(foci)
    else:
        out["echogenic_foci"] = None
    return out


def missing_labels(missing: list[str]) -> str:
    """Physician-facing list of missing categories."""
    return ", ".join(FIELD_LABELS[f"nodule.{m}"] for m in missing)


def _with_defaults(
    features: NoduleFeatures, rules: TiradsRules
) -> tuple[NoduleFeatures, list[str]]:
    """Fill undescribed categories where the rule set says so (mixed, mostly cystic)."""
    defaults = rules.undescribed_defaults
    attributes = {"composition": features.composition, "predominant": features.predominant}
    if not defaults.applies(attributes):
        return features, []
    filled: dict[str, object] = {}
    for cat, value in defaults.values.items():
        if getattr(features, cat, None) is None:
            filled[cat] = tuple(value) if isinstance(value, list) else value
    return replace(features, **filled), list(filled)  # type: ignore[arg-type]


def not_scored(nodule_id: int, dimensions_mm: tuple[float, ...]) -> NoduleAssessment:
    """Assessment of a non-mass lesion: described in the report, never given a TI-RADS level."""
    return NoduleAssessment(
        nodule_id=nodule_id,
        max_dimension_mm=max_dimension(dimensions_mm),
        points=Points(),
        tr_level=None,
        tr_status=TrStatus.NOT_SCORED,
        missing_features=[],
        recommendation=Recommendation(
            action=RecommendationAction.NONE, rationale=RECOMMENDATION_TEXT["not_scored"]
        ),
    )


def assess(nodule_id: int, features: NoduleFeatures, rules: TiradsRules) -> NoduleAssessment:
    """Score one nodule and derive the ACR recommendation."""
    features, defaulted = _with_defaults(features, rules)
    size = max_dimension(features.dimensions_mm)
    if features.composition in rules.exempt_compositions.values:
        points = Points(composition=0, total=0)
        level = rules.level_for(0)
        return NoduleAssessment(
            nodule_id=nodule_id,
            max_dimension_mm=size,
            points=points,
            tr_level=level,
            tr_status=TrStatus.COMPLETE,
            missing_features=[] if size else ["size"],
            recommendation=_recommend(
                level, TrStatus.COMPLETE, size, [], rules, features.locations
            ),
        )
    per_cat = _category_points(features, rules)
    missing = [c for c in CATEGORIES if per_cat[c] is None]
    known = [p for p in per_cat.values() if p is not None]
    if not known:
        status, level, total = TrStatus.INSUFFICIENT, None, None
    else:
        total = sum(known)
        status = TrStatus.PROVISIONAL if missing else TrStatus.COMPLETE
        level = rules.level_for(total)
    points = Points(**per_cat, total=total)
    return NoduleAssessment(
        nodule_id=nodule_id,
        max_dimension_mm=size,
        points=points,
        tr_level=level,
        tr_status=status,
        missing_features=([] if size else ["size"]) + missing,
        defaulted_features=defaulted,
        recommendation=_recommend(level, status, size, missing, rules, features.locations),
    )


def with_physician_level(
    a: NoduleAssessment,
    level: str,
    rules: TiradsRules,
    locations: frozenset[str] = frozenset(),
) -> NoduleAssessment:
    """Report the level the physician confirmed reading; points stay as computed.

    The recommendation follows the reported level with the measured size and the nodule's
    location, so department FNA rules apply to the physician's level as well.
    """
    return a.model_copy(
        update={
            "tr_level": level,
            "tr_status": TrStatus.COMPLETE,
            "level_source": "physician",
            "computed_level": a.tr_level,
            "recommendation": _recommend(
                level, TrStatus.COMPLETE, a.max_dimension_mm, [], rules, locations
            ),
        }
    )


def _recommend(
    level: str | None,
    status: TrStatus,
    size: float | None,
    missing: list[str],
    rules: TiradsRules,
    locations: frozenset[str] = frozenset(),
) -> Recommendation:
    if level is None:
        return Recommendation(
            action=RecommendationAction.UNDETERMINED,
            rationale=RECOMMENDATION_TEXT["undetermined_tr"],
        )
    # department rules: FNA whatever the size (a provisional level is a lower bound, so a match
    # stays true when the missing features are described)
    for rule in rules.fna_always:
        if rule.level == level and (not rule.locations or locations & set(rule.locations)):
            return Recommendation(
                action=RecommendationAction.FNA,
                rationale=RECOMMENDATION_TEXT["fna_always"].format(reason=rule.reason),
            )
    limits = rules.recommendations_mm[level]
    fna_min, follow_min = limits.fna_min, limits.follow_up_min
    provisional = status is TrStatus.PROVISIONAL
    if fna_min is None and follow_min is None and not provisional:
        return Recommendation(
            action=RecommendationAction.NONE,
            rationale=RECOMMENDATION_TEXT["none_level"].format(tr=level),
        )
    if size is None:
        return Recommendation(
            action=RecommendationAction.UNDETERMINED,
            rationale=RECOMMENDATION_TEXT["undetermined_size"],
        )
    size_text = format_number(size)
    if fna_min is not None and size >= fna_min:
        # a provisional level is a lower bound, so crossing the FNA threshold is already certain
        return Recommendation(
            action=RecommendationAction.FNA,
            threshold_mm=fna_min,
            rationale=RECOMMENDATION_TEXT["fna"].format(
                size=size_text, threshold=format_number(fna_min), tr=level
            ),
        )
    if provisional:
        return Recommendation(
            action=RecommendationAction.UNDETERMINED,
            rationale=RECOMMENDATION_TEXT["undetermined_provisional"].format(
                tr=level, features=missing_labels(missing)
            ),
        )
    if follow_min is not None and size >= follow_min:
        return Recommendation(
            action=RecommendationAction.FOLLOW_UP,
            threshold_mm=follow_min,
            schedule=rules.follow_up_schedule.get(level),
            rationale=RECOMMENDATION_TEXT["follow_up"].format(
                size=size_text,
                threshold=format_number(follow_min),
                tr=level,
                schedule=rules.follow_up_schedule.get(level, ""),
            ),
        )
    return Recommendation(
        action=RecommendationAction.NONE,
        rationale=RECOMMENDATION_TEXT["none_size"].format(tr=level, size=size_text),
    )
