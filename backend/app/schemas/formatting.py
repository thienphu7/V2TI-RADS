"""Basic formatting of report text, as data (ADR 0016): never HTML."""

from enum import StrEnum
from itertools import groupby
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

MAX_TEXT = 10_000  # characters of one section
MAX_LINES = 1000
MAX_SPANS = 500  # of one line
MAX_INDENT = 4


class SpanMark(StrEnum):
    """How a piece of text is set."""

    BOLD = "bold"
    ITALIC = "italic"
    UNDERLINE = "underline"


class ListKind(StrEnum):
    """What a line of a list starts with."""

    BULLET = "bullet"
    NUMBER = "number"


def _each_once(marks: tuple[SpanMark, ...]) -> tuple[SpanMark, ...]:
    return tuple(m for m in SpanMark if m in marks)


Marks = Annotated[tuple[SpanMark, ...], AfterValidator(_each_once)]


# formatting beside a plain text: left out when there is none
OwnMarks = Annotated[Marks, Field(exclude_if=lambda v: not v)]


class FormattedSpan(BaseModel):
    """Text set in one way."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str = Field(max_length=MAX_TEXT)
    marks: Marks = Field(default=(), exclude_if=lambda v: not v)

    @field_validator("text")
    @classmethod
    def _one_line(cls, text: str) -> str:
        """A break inside a span would make the plain text a line longer than the formatted one."""
        return " ".join(text.splitlines())


class FormattedLine(BaseModel):
    """One line the physician formatted."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    spans: list[FormattedSpan] = Field(max_length=MAX_SPANS)
    list_kind: ListKind | None = Field(default=None, exclude_if=lambda v: v is None)
    indent: int = Field(default=0, ge=0, le=MAX_INDENT, exclude_if=lambda v: v == 0)

    @field_validator("spans")
    @classmethod
    def _joined(cls, spans: list[FormattedSpan]) -> list[FormattedSpan]:
        """Neighbours set the same way are one span, so equal text has one form."""
        full = (s for s in spans if s.text)
        return [
            FormattedSpan(text="".join(s.text for s in group), marks=marks)
            for marks, group in groupby(full, key=lambda s: s.marks)
        ]


FormattedText = Annotated[
    list[FormattedLine], Field(max_length=MAX_LINES, exclude_if=lambda v: not v)
]
