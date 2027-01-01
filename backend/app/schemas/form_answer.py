"""The LLM's answer for a form pack, whatever the system (ADR 0013)."""

from pydantic import BaseModel, ConfigDict

AnswerValue = bool | float | str | list[str] | dict[str, float]


class AnswerField(BaseModel):
    """One value the LLM read, with the shortest dictated phrase that says it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: AnswerValue
    quote: str | None = None


class AnswerLesion(BaseModel):
    """One lesion the LLM read: the phrase that introduced it and its values."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    quote: str | None = None
    fields: dict[str, AnswerField] = {}


class FormAnswer(BaseModel):
    """The LLM's answer for one transcript.

    ``fields`` are keyed by exam paths (``exam.comparison``), a lesion's by its key without the
    ``nodule.`` prefix (``attenuation``). Keys or values the form does not know are dropped when
    the answer is read (``domain/common/llm_answer.py``), never stored as findings.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str
    fields: dict[str, AnswerField] = {}
    nodules: list[AnswerLesion] = []
