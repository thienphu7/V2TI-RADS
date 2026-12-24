"""The nodule assessment every report carries, where TI-RADS levels do not apply."""

from app.messages.vi import RECOMMENDATION_TEXT
from app.schemas.assessment import (
    NoduleAssessment,
    Points,
    Recommendation,
    RecommendationAction,
    TrStatus,
)


def max_dimension(dimensions_mm: tuple[float, ...]) -> float | None:
    """Largest dimension, used for the FNA / follow-up thresholds."""
    return max(dimensions_mm) if dimensions_mm else None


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
