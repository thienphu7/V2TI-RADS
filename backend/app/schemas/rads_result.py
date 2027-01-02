"""The result of a RADS system as the API shows it (``ReportRead.result``, ``NoduleView.result``).

One shape for every system added after Lung-RADS. Computed by code on every read from the
effective values; the LLM never computes any of it. ``missing``, ``rules``, ``notices`` and
``awaiting_review`` are field paths and stable codes; their texts come with the field definitions.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class LesionResult(BaseModel):
    """The result of one lesion."""

    model_config = ConfigDict(frozen=True)

    category: str | None = None
    complete: bool = False  # every input its rule reads is present
    missing: list[str] = []  # field paths (nodules.<id>.<key>) still needed
    rules: list[str] = []
    notices: list[str] = []  # of this lesion alone
    measures: dict[str, float] = {}  # values code computed from the findings, by name


class ExamResult(BaseModel):
    """The result of the exam."""

    model_config = ConfigDict(frozen=True)

    applicable: bool = True  # False: the standard does not cover this patient or exam
    category: str | None = None  # printed: the physician's when confirmed, else the computed one
    computed_category: str | None = None  # always None when the standard has no decision table
    category_source: Literal["computed", "physician"] | None = None
    complete: bool = False
    label: str | None = None  # of the printed category
    management: str | None = None  # None when the standard gives none
    missing: list[str] = []
    notices: list[str] = []
    rules: list[str] = []
    # values code computed for the exam, by the path of the (empty) field each stands in for
    measures: dict[str, float] = {}
    awaiting_review: list[str] = []  # rules the result rests on that no physician has approved yet
    rules_version: str
