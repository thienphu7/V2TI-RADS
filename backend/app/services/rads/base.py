"""What shared code asks of a RADS system, without knowing which one it is.

``RadsSystem`` is the whole contract; ``tests/contract`` runs every registered system through it.
Shared code owns the case: transcript, physician values, sections, signing, audit trail. A system
owns what its form means: fields, how the dictation is read, the score and the printed report.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from app.domain.common.extraction_result import ExtractionResult
from app.domain.common.fields import ResolvedOverrides
from app.domain.common.registry import FieldRegistry
from app.domain.tirads.dictation.lexicon import CompiledRule
from app.forms.request import ExtractionRequest
from app.schemas.assessment import Issue, NoduleAssessment, ReportDocument
from app.schemas.extraction import TiradsExtraction
from app.schemas.findings import FieldState, FieldValue
from app.schemas.reports import (
    NoduleView,
    Patient,
    SlmRecord,
    SlmStatus,
    StoredReport,
    TranscriptSegment,
)
from app.schemas.templates import AnyTemplate, AnyTemplateWrite

# audit-trail kinds of the changes a system may react to (``RadsSystem.switch_target``)
TRANSCRIPT_EVENTS = frozenset({"segment_added", "segment_edited", "segment_deleted"})
DATA_EVENTS = TRANSCRIPT_EVENTS | {"override", "override_cleared"}
SLM_EVENT = "slm_extracted"


@dataclass(frozen=True)
class AnswerSlot:
    """The LLM's answer for one form: its model, and where a stored report keeps it.

    ``key`` is a field of ``SlmRecord``; it is stored with the report, so it is never renamed.
    New systems keep the default: ``answer`` holds the JSON of any model.
    """

    model: type[BaseModel]
    key: Literal["extraction", "lungrads_extraction", "answer"] = "answer"

    def store(self, record: SlmRecord, answer: BaseModel | None) -> SlmRecord:
        """The record with the answer in its place."""
        value = answer.model_dump(mode="json") if answer and self.key == "answer" else answer
        return record.model_copy(update={self.key: value})

    def read(self, record: SlmRecord) -> BaseModel | None:
        """The answer a record holds, or None (the run failed, or it answered another form)."""
        value = getattr(record, self.key)
        return self.model.model_validate(value) if isinstance(value, dict) else value


@dataclass(frozen=True)
class LlmReader:
    """How the LLM reads one form: what it is asked and what it answers.

    ``level_shorthand``: "T4" in the dictation means a level of this form, not a vertebra.
    ``years``: "năm" after a count or before a date means a year, not a 5. Off for TI-RADS only,
    which was measured without it.
    """

    request: ExtractionRequest
    answer: AnswerSlot
    level_shorthand: bool = False
    years: bool = True


@dataclass(frozen=True)
class LlmAnswer:
    """A stored answer and the model that gave it."""

    content: BaseModel
    model: str


@dataclass(frozen=True)
class Dictation:
    """The transcript of a case, as a system reads it."""

    transcript: Sequence[TranscriptSegment]
    digest: str | None  # identity of the transcript; None when there is nothing to read
    # the physician's voice profile, looked up only by a system that reads with rules
    voice_rules: Callable[[], Sequence[CompiledRule]]
    # what a signed report was read as; it stands in for the rules' reading
    signed: ExtractionResult | None = None


@dataclass(frozen=True)
class Reading:
    """Suggestions read from the dictation, and how many of them the LLM set."""

    extraction: ExtractionResult
    filled: int = 0


@dataclass(frozen=True)
class SwitchCase:
    """A case that may move to the nodule template after ``trigger`` (an audit-trail kind)."""

    trigger: str
    template_id: str
    template: Callable[[], AnyTemplate]  # raises ReportTemplateMissingError
    dictation: Dictation
    nodule_ids: Callable[[], list[int]]


@dataclass(frozen=True)
class Assessed:
    """The deterministic score of a case; the LLM never computes any of it.

    Attributes:
        nodules: Nodule id -> assessment; ``not_scored`` where TI-RADS levels do not apply.
        result: The system's own result by ``FinalizedView`` key, kept when the report is signed.
            New systems use the key ``result`` (plain JSON, not shown by the API).
        detail: Anything the system's ``build_view`` needs again; shared code never looks at it.
    """

    nodules: dict[int, NoduleAssessment]
    result: Mapping[str, Any] = field(default_factory=dict)
    detail: Any = None


@dataclass(frozen=True)
class Findings:
    """What the transcript and the physician's values give, before any template."""

    extraction: ExtractionResult
    slm_status: SlmStatus
    resolved: ResolvedOverrides
    fields: dict[str, FieldState]
    ids: list[int]
    assessed: Assessed


@dataclass(frozen=True)
class SystemView:
    """The part of the case view a system writes: nodules, reminders and the printed report."""

    nodules: list[NoduleView]
    report: ReportDocument
    issues: list[Issue]
    rules_version: str
    done: list[Issue] = field(default_factory=list)  # checklist items already satisfied
    # the v1 API always carries the TI-RADS contract; it is empty for every other system
    extraction: TiradsExtraction = field(default_factory=TiradsExtraction)


@dataclass(frozen=True)
class ExamCategory:
    """The exam category a case-list row shows, and its S modifier."""

    category: str | None = None
    s: bool | None = None


class RadsSystem(Protocol):
    """One RADS system. ``registry.FACTORIES`` lists the implementations."""

    @property
    def form_id(self) -> str:
        """Id of its form pack, stored with every report made with it."""
        ...

    @property
    def name(self) -> str:
        """Name of the classification in messages to developers ("Lung-RADS")."""
        ...

    @property
    def registry(self) -> FieldRegistry:
        """The fields of the form and the values each accepts."""
        ...

    @property
    def answer(self) -> AnswerSlot:
        """The LLM's answer model and where it is stored."""
        ...

    # -- templates
    @property
    def templates(self) -> Mapping[str, AnyTemplate]:
        """The built-in report templates by id."""
        ...

    @property
    def custom_templates(self) -> bool:
        """Whether physicians may add templates; False: the form pack's are the only ones."""
        ...

    def custom_template(self, template_id: str, body: AnyTemplateWrite) -> AnyTemplate:
        """The template a physician saves; ``TemplateInvalidError`` when the form refuses it.

        Called only when ``custom_templates`` is true.
        """
        ...

    @property
    def template_copy_key(self) -> Literal["template_snapshot", "lung_template_snapshot"]:
        """The ``ReportState`` field that keeps a report's template; never renamed.

        ``template_snapshot`` for every system whose templates are ``ReportTemplate``.
        """
        ...

    def default_labels(self, template: AnyTemplate) -> Mapping[str, str]:
        """Names of the default phrases a template can print."""
        ...

    def switch_target(self, case: SwitchCase) -> str | None:
        """The template a normal case moves to now that it has a nodule; None: it stays."""
        ...

    # -- reading
    def keyterms(self) -> Sequence[str]:
        """Words a cloud speech engine is told to expect: no number, no negated phrase."""
        ...

    def reader(self) -> LlmReader:
        """The LLM request and answer model of the form."""
        ...

    def read(self, dictation: Dictation, answer: LlmAnswer | None, waiting: bool) -> Reading:
        """Suggestions for the draft.

        ``answer`` is the LLM's, None when there is none. ``waiting``: it answers an earlier
        transcript, and the one for the current transcript is on its way.
        """
        ...

    # -- scoring and report
    def assess(
        self,
        report: StoredReport,
        patient: Callable[[], Patient | None],
        fields: dict[str, FieldState],
        ids: list[int],
    ) -> Assessed:
        """Score the effective values, by code alone; ``patient`` is looked up only if called."""
        ...

    def exam_category(self, result: Mapping[str, Any]) -> ExamCategory:
        """The case-list category, from ``Assessed.result`` or what a signed report kept of it."""
        ...

    def build_view(
        self,
        report: StoredReport,
        patient: Patient,
        template: AnyTemplate,
        found: Findings,
        stale_sections: list[str],
    ) -> SystemView:
        """Print the report and check it; ``stale_sections`` were edited before later findings."""
        ...

    # -- names
    def label(self, path: str) -> str:
        """Label of a concrete field path (``nodules.3.size``)."""
        ...

    def describe(self, path: str, value: FieldValue) -> str:
        """A value as the audit trail and the reminders print it."""
        ...

    def field_definitions(self) -> dict[str, Any]:
        """Labels, options, findings layout and scoring reference, as the UI reads them."""
        ...
