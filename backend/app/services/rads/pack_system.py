"""A RADS system made from its form pack: everything but the category (ADR 0017).

A new system is a class with ``name``, ``notice_texts`` and ``score``. Fields, AI reading, report,
reminders and templates come from the pack; no rule reads the transcript (ADR 0012 §2).
"""

import json
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, ClassVar, Literal

from app.core.errors import TemplateInvalidError
from app.domain.common.assessment import not_scored
from app.domain.common.extraction_result import ExtractionResult
from app.domain.common.fields import manual_anchor
from app.domain.common.issues import report_issues
from app.domain.common.llm_answer import AnswerSegment, read_answer
from app.domain.common.negation import DenialCheck, pack_normal
from app.domain.common.pack_checks import pack_issues
from app.domain.common.pack_layout import pack_definitions
from app.domain.common.pack_report import (
    NO_LESION_PHRASE,
    PackReportContext,
    default_labels,
    render_pack_report,
)
from app.domain.common.pack_result import finished
from app.domain.common.registry import field_key, registry_from_pack
from app.domain.common.text import format_number
from app.forms import pack_folder, pack_ontology
from app.forms.extraction import form_extraction_request
from app.forms.keyterms import MAX_TERMS, pack_keyterms
from app.forms.report import pack_report
from app.messages.vi import AUDIT, SECTION_TITLES
from app.schemas.findings import FieldState, FieldValue
from app.schemas.form_answer import FormAnswer
from app.schemas.rads_result import ExamResult, LesionResult
from app.schemas.reports import NoduleView, Patient, StoredReport
from app.schemas.templates import (
    AnyTemplate,
    AnyTemplateWrite,
    BlockType,
    ReportTemplate,
    TemplateKind,
    TemplateWrite,
)
from app.services.rads.base import (
    DATA_EVENTS,
    SLM_EVENT,
    AnswerSlot,
    Assessed,
    Dictation,
    ExamCategory,
    Findings,
    LlmAnswer,
    LlmReader,
    Reading,
    SwitchCase,
    SystemView,
)

RESULT = "result"  # the key of ``Assessed.result``


@dataclass(frozen=True)
class ScoreInput:
    """What a system computes its category from: effective values, never the transcript."""

    values: Mapping[str, FieldValue]
    ids: Sequence[int]
    exam_date: date
    age: int | None


def _age_at(born: date, day: date) -> int | None:
    years = day.year - born.year - ((day.month, day.day) < (born.month, born.day))
    return years if years >= 0 else None


class PackSystem(ABC):
    """``RadsSystem`` for a form pack with a ``report`` block."""

    name: ClassVar[str]
    notice_texts: ClassVar[Mapping[str, str]]
    prompt_version: ClassVar[str] = "v1"
    answer = AnswerSlot(FormAnswer)
    custom_templates = True
    template_copy_key: Literal["template_snapshot"] = "template_snapshot"

    def __init__(self, forms_dir: str | Path, form_id: str) -> None:
        """Read the pack; an invalid one stops the start."""
        self.form_id = form_id
        self.folder = pack_folder(forms_dir, form_id)
        self.ontology, self.raw = pack_ontology(forms_dir, form_id)
        self.registry = registry_from_pack(self.ontology, form_id)
        self.layout = pack_report(self.ontology)
        self.denials = DenialCheck(self.ontology, pack_normal(self.ontology))
        self.templates = self._built_in()

    @abstractmethod
    def score(self, case: ScoreInput) -> tuple[dict[int, LesionResult], ExamResult]:
        """The category of each lesion and of the exam, by code alone."""

    def rank(self, code: str) -> int:
        """How high a category is, to take the exam's from its lesions."""
        return next((c.rank for c in self.ontology.categories() if c.code == code), -1)

    # -- templates
    def _built_in(self) -> dict[str, ReportTemplate]:
        out: dict[str, ReportTemplate] = {}
        for path in sorted((self.folder / "templates").glob("*.json")):
            raw = json.loads(path.read_text(encoding="utf-8"))
            tpl = ReportTemplate.model_validate({**raw, "builtin": True}, extra="forbid")
            if tpl.id in out or tpl.form_id != self.form_id:
                raise ValueError(f"{path.name}: template id used twice, or of another form")
            self._check_template(tpl)
            out[tpl.id] = tpl
        return out

    def _check_template(self, template: ReportTemplate | TemplateWrite) -> None:
        """Every section and the lesions have one block, switched off or not.

        A finding of a block that is off is still printed in its place.
        """
        blocks = template.blocks
        listed = [b.id for b in blocks if b.type is BlockType.SECTION]
        listed += [b.type.value for b in blocks if b.type is BlockType.LESIONS]
        wanted = [*self.layout.sections, BlockType.LESIONS.value]
        if missing := [key for key in wanted if key not in listed]:
            raise TemplateInvalidError(f"Blocks missing: {', '.join(missing)}")
        kinds = {BlockType.SECTION, BlockType.LESIONS, BlockType.CUSTOM}
        if len(listed) != len(wanted) or {b.type for b in blocks} - kinds:
            raise TemplateInvalidError("Blocks used twice or not of this form")
        if unknown := set(template.phrases) - {NO_LESION_PHRASE}:
            raise TemplateInvalidError(f"Unknown phrases: {', '.join(sorted(unknown))}")

    def custom_template(self, template_id: str, body: AnyTemplateWrite) -> AnyTemplate:
        """The template as it was sent, when every block is there."""
        if not isinstance(body, TemplateWrite):
            raise TemplateInvalidError(f"Not a {self.name} template")
        self._check_template(body)
        return ReportTemplate(id=template_id, builtin=False, **body.model_dump())

    def default_labels(self, template: AnyTemplate) -> Mapping[str, str]:
        """Names of the normal sentences of the template."""
        assert isinstance(template, ReportTemplate)
        return default_labels(template)

    def switch_target(self, case: SwitchCase) -> str | None:
        """The built-in lesion template, once a normal case has a lesion."""
        if case.trigger not in DATA_EVENTS | {SLM_EVENT}:
            return None
        nodule = (t.id for t in self.templates.values() if t.kind is TemplateKind.NODULE)
        target = next(nodule, None)
        if target is None or case.template().kind != TemplateKind.NORMAL:
            return None
        return target if case.nodule_ids() else None

    # -- reading
    def keyterms(self) -> Sequence[str]:
        """The name of the system, which is always dictated, then the phrases of the pack."""
        return [self.name, *pack_keyterms(self.ontology)][:MAX_TERMS]

    def reader(self) -> LlmReader:
        """The LLM request of the pack."""
        request = form_extraction_request(
            self.ontology, self.folder, self.form_id, self.prompt_version
        )
        return LlmReader(request, self.answer)

    def read(self, dictation: Dictation, answer: LlmAnswer | None, waiting: bool) -> Reading:
        """The LLM's reading of this exact transcript, without what its own quotes deny."""
        if answer is None or waiting or dictation.digest is None:
            return Reading(ExtractionResult(suggestions={}, nodule_ids=[], nodule_evidence={}))
        assert isinstance(answer.content, FormAnswer)
        segments = [
            AnswerSegment(id=s.id, text=s.text, at=s.started_at.isoformat())
            for s in dictation.transcript
        ]
        found = read_answer(
            answer.content, segments, self.registry, self.label, answer.model, dictation.digest
        )
        kept = self.denials.withhold(found)
        return Reading(kept, len(kept.suggestions))

    # -- scoring and report
    def assess(
        self,
        report: StoredReport,
        patient: Callable[[], Patient | None],
        fields: dict[str, FieldState],
        ids: list[int],
    ) -> Assessed:
        """The system's score, then the physician's confirmed category over it."""
        day, known = report.order.ordered_at.date(), patient()
        age = _age_at(known.date_of_birth, day) if known else None
        values = {path: st.value for path, st in fields.items()}
        lesions, exam = self.score(ScoreInput(values, ids, day, age))
        per_exam = self.layout.conclusion.exam
        exam = finished(self.ontology, fields, ids, lesions, exam, self.rank, per_exam)
        scored = {nid: not_scored(nid, ()) for nid in ids}
        return Assessed(nodules=scored, result={RESULT: exam}, detail=lesions)

    def exam_category(self, result: Mapping[str, Any]) -> ExamCategory:
        """The printed category."""
        exam: ExamResult | None = result.get(RESULT)
        return ExamCategory(exam.category) if exam else ExamCategory()

    def build_view(
        self,
        report: StoredReport,
        patient: Patient,
        template: AnyTemplate,
        found: Findings,
        stale_sections: list[str],
    ) -> SystemView:
        """The lesions, the printed report and its reminders."""
        assert isinstance(template, ReportTemplate)
        lesions: dict[int, LesionResult] = found.assessed.detail
        state, labels = report.state, default_labels(template)
        context = PackReportContext(
            name=self.name,
            onto=self.ontology,
            layout=self.layout,
            template=template,
            order=report.order,
            fields=found.fields,
            nodule_ids=found.ids,
            lesions=lesions,
            exam=found.assessed.result[RESULT],
            section_edits=state.section_edits,
            section_formats=state.section_formats,
            confirmed_defaults=state.confirmed_defaults,
        )
        doc, unprinted = render_pack_report(context)
        title = next(b.title for b in template.blocks if b.type is BlockType.LESIONS)
        names = {nid: f"{title} {n}" for n, nid in enumerate(found.ids, start=1)}
        anchors = found.extraction.nodule_anchors
        nodules = [
            NoduleView(
                id=nid,
                index=index,
                assessment=found.assessed.nodules[nid],
                anchor=anchors.get(nid, manual_anchor(nid)),
                result=lesions[nid],
            )
            for index, nid in enumerate(found.ids, start=1)
        ]
        issues = [
            *pack_issues(
                context,
                names,
                self.raw.get("thresholds") or {},
                self.notice_texts,
                unprinted,
                found.extraction.denied,
            ),
            *report_issues(
                found.fields,
                report.order.clinical_diagnosis,
                stale_sections,
                SECTION_TITLES,
                doc.defaults_in_use,
                labels,
            ),
        ]
        version = self.ontology.standard.rules_version
        return SystemView(nodules=nodules, report=doc, issues=issues, rules_version=version)

    # -- names
    def label(self, path: str) -> str:
        """Label of a concrete field path, or of a lesion (``nodules.3``)."""
        parts = path.split(".")
        if len(parts) == 2 and parts[0] == "nodules":
            return self.layout.lesion_name
        spec = self.ontology.fields.get(field_key(path))
        return spec.label if spec else path

    def describe(self, path: str, value: FieldValue) -> str:
        """A value as the audit trail and the reminders print it."""
        if value is None:
            return AUDIT["value_unknown"]
        key = field_key(path)
        options = self.ontology.values_of(key) if key in self.ontology.fields else {}
        if isinstance(value, dict):
            return " x ".join(format_number(d) for d in value.values() if d is not None) + " mm"
        listed = value if isinstance(value, list) else [value]
        return ", ".join(
            options[v].label if isinstance(v, str) and v in options else str(v) for v in listed
        )

    def field_definitions(self) -> dict[str, Any]:
        """Labels, options, findings column, categories and texts, all from the pack."""
        return pack_definitions(self.ontology, self.layout, self.name, dict(self.notice_texts))
