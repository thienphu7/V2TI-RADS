"""Lung-RADS results as the API shows them (additive blocks of ``ReportRead`` and ``NoduleView``).

Computed on every read from the effective values (LLM suggestions and physician values) by the
Lung-RADS engine (``domain/lungrads``); the LLM never computes a category. Keys are the engine's
stable codes (categories, recommendation keys, rule ids, notices) and ontology field paths; the
Vietnamese text comes from the pack ontology. The LLM's answer model is at the end.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict


class LungFollowUp(BaseModel):
    """When the next low-dose CT is due, counted from the exam date (ACR note 2)."""

    model_config = ConfigDict(frozen=True)

    months_min: int
    months_max: int
    earliest: date | None
    latest: date | None


class NoduleLungRads(BaseModel):
    """Lung-RADS result of one nodule (``NoduleView.lungrads``)."""

    model_config = ConfigDict(frozen=True)

    category: str | None  # a lower bound when not complete
    mean_diameter_mm: float | None
    complete: bool
    rules: list[str]
    missing: list[str]  # field paths (nodules.<id>.<key>) the table still needs
    suggest_4x: bool = False  # X-4X: the physician decides


class LungRadsView(BaseModel):
    """Lung-RADS result of the exam (``ReportRead.lungrads``)."""

    model_config = ConfigDict(frozen=True)

    applicable: bool  # False for a known lung cancer (ACR note 16)
    category: str | None  # printed: the physician's when confirmed, else the computed one
    computed_category: str | None
    category_source: Literal["computed", "physician"] | None
    s: bool
    complete: bool  # every input the table reads is present
    recommendation: str | None  # engine recommendation key
    recommendation_text: str | None  # management text of the printed category (ontology)
    follow_up: LungFollowUp | None
    suggest_0: bool  # E0-INFECTION: category 0 suggested, never set
    zero_reasons: list[str]
    suggest_s: bool  # S suggested from the findings, never set
    s_reasons: list[str]  # field paths that suggest S
    missing: list[str]
    notices: list[str]
    rules: list[str]
    rules_version: str
    consider_pet_ct: bool = False
    suggest_4x: bool = False
    # which follow-up this exam is (`exam.follow_up_type`); derived = from the two dates
    follow_up_type: str | None = None
    follow_up_type_derived: bool = False
    # proposed rules (P1-P7) the result rests on, until a physician decides on them
    awaiting_review: list[str] = []


# -- the LLM's answer (ADR 0013) ---------------------------------------------------------------

LUNG_EXTRACTION_SCHEMA_VERSION = "0.1"
LungAnswerValue = bool | float | str | list[str] | dict[str, float]


class LungAnswerField(BaseModel):
    """One value the LLM read, with the shortest dictated phrase that says it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: LungAnswerValue
    quote: str | None = None


class LungAnswerNodule(BaseModel):
    """One lung nodule the LLM read: the phrase that introduced it and its values."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    quote: str | None = None
    fields: dict[str, LungAnswerField] = {}


class LungExtraction(BaseModel):
    """The LLM's answer for a Lung-RADS transcript (owner decision 1, 2026-12-09).

    ``fields`` are keyed by exam paths (``exam.comparison``), a nodule's by its key without the
    ``nodule.`` prefix (``attenuation``). Keys or values the form does not know are dropped when
    the answer is read (``domain/lungrads/extraction.py``), never stored as findings.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.1"]
    fields: dict[str, LungAnswerField] = {}
    nodules: list[LungAnswerNodule] = []
