"""Rule-engine output and report view.

``TiradsAssessment`` is the rule-engine contract; ``make ontology`` generates
the pack's schemas/tirads_assessment.schema.json from it, so the file cannot drift from the code.
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.formatting import ListKind, Marks


class Severity(StrEnum):
    """Issue severity: errors block finalisation, warnings and info do not."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class TrStatus(StrEnum):
    """How complete the TI-RADS computation is."""

    COMPLETE = "complete"
    PROVISIONAL = "provisional"
    INSUFFICIENT = "insufficient"
    NOT_SCORED = "not_scored"  # non-mass lesion: TI-RADS does not apply


class RecommendationAction(StrEnum):
    """ACR management recommendation."""

    FNA = "fna"
    FOLLOW_UP = "follow_up"
    NONE = "none"
    UNDETERMINED = "undetermined"


class Issue(BaseModel):
    """Completeness or consistency finding shown to the physician."""

    model_config = ConfigDict(frozen=True)

    code: str
    severity: Severity
    field: str | None
    message: str
    done: bool = False  # a completeness item that is now satisfied (shown struck through)


class Points(BaseModel):
    """Points per ACR category; None when the category was not described."""

    model_config = ConfigDict(frozen=True)

    composition: int | None = None
    echogenicity: int | None = None
    shape: int | None = None
    margin: int | None = None
    echogenic_foci: int | None = None
    total: int | None = None


class Recommendation(BaseModel):
    """Management recommendation with its rationale."""

    model_config = ConfigDict(frozen=True)

    action: RecommendationAction
    rationale: str
    threshold_mm: float | None = None
    schedule: str | None = None


class NoduleAssessment(BaseModel):
    """Rule-engine result for one nodule."""

    model_config = ConfigDict(frozen=True)

    nodule_id: int
    max_dimension_mm: float | None
    points: Points
    tr_level: str | None
    tr_status: TrStatus
    recommendation: Recommendation
    missing_features: list[str]
    defaulted_features: list[str] = []  # not described, scored with the rule-set defaults
    issues: list[Issue] = []
    # where tr_level comes from: the points, or the level the physician confirmed reading;
    # computed_level keeps the points-based level either way
    level_source: Literal["points", "physician"] = "points"
    computed_level: str | None = None


class TiradsAssessment(BaseModel):
    """Everything the rule engine derives for one report; never produced by the SLM."""

    schema_version: Literal["1.1"] = "1.1"
    rules_version: str
    nodules: list[NoduleAssessment]
    report_issues: list[Issue] = []


class SpanStatus(StrEnum):
    """Provenance of a piece of report text."""

    CONFIRMED = "confirmed"
    SUGGESTED = "suggested"
    DEFAULT = "default"
    DEFAULT_CONFIRMED = "default_confirmed"
    MISSING = "missing"
    RECORD = "record"
    EDITED = "edited"
    TEXT = "text"


class ReportSpan(BaseModel):
    """Piece of report text; ``field`` links it to the findings panel."""

    model_config = ConfigDict(frozen=True)

    text: str
    status: SpanStatus = SpanStatus.TEXT
    field: str | None = None
    default_key: str | None = None
    marks: Marks = Field(default=(), exclude_if=lambda v: not v)


class ReportLine(BaseModel):
    """One printed line."""

    model_config = ConfigDict(frozen=True)

    spans: list[ReportSpan]
    indent: int = 0
    # a line of a list, and what it starts with ("•", "2."): counted once, here, so that the
    # screen, the print and the plain text show the same number
    list_kind: ListKind | None = Field(default=None, exclude_if=lambda v: v is None)
    marker: str | None = Field(default=None, exclude_if=lambda v: v is None)

    @property
    def text(self) -> str:
        """Plain text of the line, with its list marker."""
        text = "".join(s.text for s in self.spans)
        return f"{self.marker} {text}" if self.marker else text


class ReportSection(BaseModel):
    """CHẨN ĐOÁN, KỸ THUẬT, MÔ TẢ or KẾT LUẬN."""

    model_config = ConfigDict(frozen=True)

    key: str
    title: str
    lines: list[ReportLine]
    edited: bool = False


class ReportDocument(BaseModel):
    """Report body shared by the editor and the print preview."""

    model_config = ConfigDict(frozen=True)

    sections: list[ReportSection]
    defaults_in_use: list[str] = []
