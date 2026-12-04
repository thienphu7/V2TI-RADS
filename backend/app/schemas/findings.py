"""Findings state shared by extraction, the rule engine, report rendering and the API.

Findings are a flat map from field path (e.g. ``nodules.1.echogenicity``) to a value. Three
layers are kept apart: what the extractor suggested from the transcript, what the physician
set (overrides), and the effective value that drives scoring and the report.
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

FieldValue = str | float | bool | list[str] | dict[str, float | None] | None


class FieldStatus(StrEnum):
    """Where an effective value comes from."""

    CONFIRMED = "confirmed"  # set or accepted by the physician
    SUGGESTED = "suggested"  # extracted from dictation, not yet confirmed
    MISSING = "missing"  # never mentioned
    UNKNOWN = "unknown"  # physician marked it as not determinable


class Evidence(BaseModel):
    """Transcript span that produced a suggestion, shown to the physician as-is."""

    model_config = ConfigDict(frozen=True)

    segment_id: str
    quote: str
    phrase: str
    rule: str
    rule_label: str
    fuzzy: bool = False
    at: str | None = None
    # rules = lexicon pattern; slm = filled by the SLM where the rules found nothing
    source: Literal["rules", "slm"] = "rules"


class Suggestion(BaseModel):
    """Value proposed by the extractor."""

    model_config = ConfigDict(frozen=True)

    value: FieldValue
    evidence: Evidence
    # what the other reader (rules or SLM) read for the same field when the two disagree; the
    # physician is asked to choose instead of one reading silently winning
    alternative: FieldValue = None


class Override(BaseModel):
    """Value set by the physician; never replaced by later dictation."""

    model_config = ConfigDict(frozen=True)

    value: FieldValue
    at: str
    suggestion: FieldValue = None
    # Identity of the nodule the value was set on (``nodules.*`` paths only). Nodule numbers
    # are re-issued from the transcript on every read, so the number in the path alone cannot
    # tell which nodule was meant once a sentence is edited or deleted. None = saved before
    # anchors existed (see ReportService._bind_legacy_overrides).
    anchor: str | None = None


class FieldState(BaseModel):
    """Effective value of one field with its provenance."""

    model_config = ConfigDict(frozen=True)

    path: str
    value: FieldValue
    status: FieldStatus
    suggestion: FieldValue = None
    evidence: Evidence | None = None
    overridden: bool = False
    # the other reader's value while the physician has not chosen (see Suggestion.alternative)
    alternative: FieldValue = None
