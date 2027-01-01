"""Lung-RADS as shared code uses it: pack ontology, field registry, rule set, report.

One instance per version (``data/forms/lungrads-2022/``, ``lungrads-2026/``; ADR 0015), read once at
start when ``V2R_FORMS`` lists it. Lung-RADS is read by ASR + LLM only (ADR 0011 §6, ADR 0012 §2):
nothing here reads the transcript.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from app.core.errors import TemplateInvalidError
from app.domain.common.assessment import not_scored
from app.domain.common.extraction_result import ExtractionResult
from app.domain.common.fields import manual_anchor
from app.domain.common.issues import nodule_label, report_issues
from app.domain.common.registry import LONG_SHORT_AXES, FieldRegistry, registry_from_pack
from app.domain.lungrads.assess import assess_exam
from app.domain.lungrads.checks import field_key, lung_issues, not_printed_issue
from app.domain.lungrads.extraction import AnswerSegment, lung_extraction_result
from app.domain.lungrads.inputs import exam_input
from app.domain.lungrads.layout import CATEGORY_PATH, S_PATH, YES_NO_FIELDS, layout_of, unit_of
from app.domain.lungrads.models import ExamAssessment
from app.domain.lungrads.negation import withhold_denied
from app.domain.lungrads.render import (
    DEFAULT_LABELS,
    DEFAULT_PHRASES,
    EDITABLE_PHRASES,
    LungPackWording,
    LungRadsSuggestion,
    LungReportContext,
    render_lung_report,
    unprinted_fields,
    wording_from_pack,
)
from app.domain.lungrads.rules import LungRadsRules, rules_from_ontology
from app.domain.lungrads.template import (
    LungBlockType,
    LungReportTemplate,
    LungTemplateKind,
)
from app.domain.lungrads.view import LungResult, lung_view
from app.forms import LUNGRADS_FORM_ID, pack_folder, pack_ontology
from app.forms.extraction import form_extraction_request
from app.forms.fields import FieldKind
from app.forms.keyterms import pack_keyterms
from app.forms.ontology import PackOntology
from app.messages.lungrads import (
    LUNG_AXIS_LABELS,
    LUNG_LAYOUT_TEXT,
    NOTICE_TEXTS,
    NOTICE_TEXTS_OF,
    ZERO_REASON_TEXTS,
)
from app.messages.vi import AUDIT, SECTION_TITLES
from app.schemas.findings import FieldState, FieldValue
from app.schemas.lungrads import LungExtraction, LungRadsView
from app.schemas.reports import NoduleView, Patient, StoredReport
from app.schemas.templates import AnyTemplate, AnyTemplateWrite, LungTemplateWrite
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

# of every version of the form; on lungrads-2022 it measured better than v1
# (eval/results/2026-12-24-lungrads-merged-forms.md)
PROMPT_VERSION = "v2"
_ANSWER = AnswerSlot(LungExtraction, "lungrads_extraction")


def load_lung_templates(directory: Path) -> dict[str, LungReportTemplate]:
    """Built-in lung templates by id; an invalid file stops the caller, like the TI-RADS ones."""
    out: dict[str, LungReportTemplate] = {}
    for path in sorted(directory.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        tpl = LungReportTemplate.model_validate({**raw, "builtin": True}, extra="forbid")
        if tpl.id in out:
            raise ValueError(f"{path.name}: template id {tpl.id!r} is used twice")
        out[tpl.id] = tpl
    return out


def _axes(fields: dict[str, FieldState], nid: int) -> tuple[float, ...]:
    """Axes of a nodule size, for its "not scored" TI-RADS assessment."""
    st = fields.get(f"nodules.{nid}.size")
    value = st.value if st else None
    if not isinstance(value, dict):
        return ()
    return tuple(float(v) for v in value.values() if isinstance(v, int | float) and v > 0)


@dataclass(frozen=True)
class _Scored:
    """The engine's assessment and the views built from it (``Assessed.detail``)."""

    exam: ExamAssessment
    result: LungResult


@dataclass(frozen=True)
class LungRadsSystem:
    """Everything the Lung-RADS form brings, built from its pack."""

    ontology: PackOntology
    registry: FieldRegistry
    rules: LungRadsRules
    # the report: wording of the pack ontology and the pack's templates (PR #92, #97)
    wording: LungPackWording
    templates: dict[str, LungReportTemplate]
    folder: Path
    form_id: str = LUNGRADS_FORM_ID
    name: str = "Lung-RADS"
    answer: AnswerSlot = _ANSWER
    custom_templates: bool = True
    template_copy_key: Literal["lung_template_snapshot"] = "lung_template_snapshot"

    @classmethod
    def load(cls, forms_dir: str | Path, form_id: str = LUNGRADS_FORM_ID) -> "LungRadsSystem":
        """Read the pack: ontology, registry, the engine's rule set, report wording, templates."""
        onto, raw = pack_ontology(forms_dir, form_id)
        folder = pack_folder(forms_dir, form_id)
        templates = load_lung_templates(folder / "templates")
        if strangers := [t.id for t in templates.values() if t.form_id != form_id]:
            raise ValueError(f"templates of {form_id} name another form: {strangers}")
        return cls(
            ontology=onto,
            registry=registry_from_pack(onto, form_id),
            rules=rules_from_ontology(raw),
            wording=wording_from_pack(raw),
            templates=templates,
            folder=folder,
            form_id=form_id,
        )

    def nodule_template(self) -> LungReportTemplate | None:
        """The built-in template a normal case moves to once it has a nodule."""
        return next((t for t in self.templates.values() if t.kind is LungTemplateKind.NODULE), None)

    def custom_template(self, template_id: str, body: AnyTemplateWrite) -> LungReportTemplate:
        """The template, with only the sentences that differ from the form's.

        Every block must be there, switched off or not: a finding of a block that is off is still
        printed, one of a block that is missing would not be.
        """
        if not isinstance(body, LungTemplateWrite):
            raise TemplateInvalidError(f"Not a {self.name} template")
        listed = {b.type for b in body.blocks}
        if missing := [t.value for t in LungBlockType if t not in listed | {LungBlockType.CUSTOM}]:
            raise TemplateInvalidError(f"Blocks missing: {', '.join(missing)}")
        # the renderer ends the sentence
        phrases = {key: text.strip().rstrip(". ") for key, text in body.phrases.items()}
        refused = [k for k, text in phrases.items() if k not in EDITABLE_PHRASES or not text]
        if refused:
            raise TemplateInvalidError(
                f"Phrases that are empty or not a template's to change: {', '.join(refused)}"
            )
        changed = {k: text for k, text in phrases.items() if text != DEFAULT_PHRASES[k]}
        try:
            return LungReportTemplate.model_validate(
                {**body.model_dump(), "id": template_id, "phrases": changed}
            )
        except ValidationError as exc:
            raise TemplateInvalidError(str(exc.errors()[0]["msg"])) from exc

    def _with_pack_wording(self, template: LungReportTemplate) -> LungReportTemplate:
        """A physician's template prints the version and other fixed wording of the pack."""
        if template.builtin:
            return template
        fixed = {
            key: text
            for built_in in self.templates.values()
            for key, text in built_in.phrases.items()
            if key not in EDITABLE_PHRASES
        }
        return template.model_copy(update={"phrases": {**template.phrases, **fixed}})

    @property
    def ontology_version(self) -> str:
        """Version and content hash of the ontology, as field definitions report it."""
        return f"{self.ontology.ontology_version}+{self.ontology.content_hash()}"

    def label(self, path: str) -> str:
        """Label of a concrete path (``nodules.3.size`` is labelled as ``nodule.size``)."""
        parts = path.split(".")
        if len(parts) == 2 and parts[0] == "nodules":
            return LUNG_LAYOUT_TEXT["nodule_tab"]
        key = field_key(path)
        field = self.ontology.fields.get(key)
        return field.label if field else path

    def describe(self, path: str, value: FieldValue) -> str:
        """A value as the audit trail and reminders print it."""
        if value is None:
            return AUDIT["value_unknown"]
        key = field_key(path)
        options = self.ontology.values_of(key) if key in self.ontology.fields else {}
        if isinstance(value, list):
            return ", ".join(options[v].label if v in options else v for v in value)
        if isinstance(value, dict):
            return " x ".join(f"{d:g}" for d in value.values() if d is not None) + " mm"
        if isinstance(value, str):
            return options[value].label if value in options else value
        return str(value)

    def keyterms(self) -> Sequence[str]:
        """The phrases of the pack; not measured yet, there are no lung recordings."""
        return pack_keyterms(self.ontology)

    def reader(self) -> LlmReader:
        """The LLM request of the pack (prompt in the pack, owner decision 1)."""
        request = form_extraction_request(self.ontology, self.folder, self.form_id, PROMPT_VERSION)
        return LlmReader(request, self.answer)

    def read(self, dictation: Dictation, answer: LlmAnswer | None, waiting: bool) -> Reading:
        """The LLM's reading alone: no rule ever reads this transcript (ADR 0012 §2).

        Only an answer for this exact transcript is used. Without one (LLM off, failed, still
        running, or the transcript changed since) the draft has no LLM values: the physician
        fills the fields by hand, and the physician's own values are kept either way.
        """
        if answer is None or waiting or dictation.digest is None:
            return Reading(ExtractionResult(suggestions={}, nodule_ids=[], nodule_evidence={}))
        assert isinstance(answer.content, LungExtraction)
        segments = [
            AnswerSegment(id=s.id, text=s.text, at=s.started_at.isoformat())
            for s in dictation.transcript
        ]
        result = lung_extraction_result(
            answer.content, segments, self.registry, self.label, answer.model, dictation.digest
        )
        kept = withhold_denied(result, self.ontology)
        return Reading(kept, len(kept.suggestions))

    def default_labels(self, template: AnyTemplate) -> Mapping[str, str]:
        """Names of the default phrases, the same for every template of the pack."""
        return DEFAULT_LABELS

    def switch_target(self, case: SwitchCase) -> str | None:
        """The nodule template, once a normal case has a nodule (read by the LLM or by hand)."""
        if case.trigger not in DATA_EVENTS and case.trigger != SLM_EVENT:
            return None
        target = self.nodule_template()
        if target is None or case.template().kind != LungTemplateKind.NORMAL:
            return None
        return target.id if case.nodule_ids() else None

    def assess(
        self,
        report: StoredReport,
        patient: Callable[[], Patient | None],
        fields: dict[str, FieldState],
        ids: list[int],
    ) -> Assessed:
        """The exam category by the Lung-RADS engine; nodules get no TI-RADS level."""
        exam_date = report.order.ordered_at.date()
        known = patient()
        exam = exam_input(fields, ids, exam_date, known.date_of_birth if known else None)
        assessed = assess_exam(exam, self.rules)
        categories = {c.code: c for c in self.ontology.categories()}
        result = lung_view(assessed, fields, ids, categories, self.rules, exam_date, exam)
        return Assessed(
            nodules={nid: not_scored(nid, _axes(fields, nid)) for nid in ids},
            result={"lungrads": result.exam},
            detail=_Scored(assessed, result),
        )

    def exam_category(self, result: Mapping[str, Any]) -> ExamCategory:
        """The printed category and S."""
        exam: LungRadsView | None = result.get("lungrads")
        return ExamCategory(exam.category, exam.s) if exam else ExamCategory()

    def build_view(
        self,
        report: StoredReport,
        patient: Patient,
        template: AnyTemplate,
        found: Findings,
        stale_sections: list[str],
    ) -> SystemView:
        """Lung-RADS result per nodule, the screening report and its reminders."""
        assert isinstance(template, LungReportTemplate)
        scored = found.assessed.detail
        assert isinstance(scored, _Scored)
        state = report.state
        fields, ids, exam = found.fields, found.ids, scored.result.exam
        # the engine's category is printed as a suggestion only once the exam is complete; S is
        # never printed from a suggestion (the physician sets incidental.significant)
        computed = exam.computed_category if exam.complete else None
        context = LungReportContext(
            template=self._with_pack_wording(template),
            order=report.order,
            fields=fields,
            nodule_ids=ids,
            wording=self.wording,
            suggestion=LungRadsSuggestion(
                category=computed,
                s_reasons=tuple(exam.s_reasons),
                recommendation=exam.recommendation,
            ),
            means={
                nid: view.mean_diameter_mm
                for nid, view in scored.result.nodules.items()
                if view.mean_diameter_mm is not None
            },
            section_edits=state.section_edits,
            section_formats=state.section_formats,
            confirmed_defaults=state.confirmed_defaults,
        )
        doc = render_lung_report(context)
        nodules = [
            NoduleView(
                id=nid,
                index=index,
                assessment=found.assessed.nodules[nid],
                anchor=found.extraction.nodule_anchors.get(nid, manual_anchor(nid)),
                lungrads=scored.result.nodules.get(nid),
            )
            for index, nid in enumerate(ids, start=1)
        ]
        labels = [(n.id, nodule_label(n.index)) for n in nodules]
        findings = lung_issues(
            scored.exam,
            scored.result,
            fields,
            labels,
            self.ontology,
            report.order.ordered_at.date(),
            found.extraction.denied,
        )
        named = {issue.field for issue in findings}
        issues = [
            *findings,
            *not_printed_issue(
                unprinted_fields(context), fields, dict(labels), self.ontology, named
            ),
            *report_issues(
                fields,
                report.order.clinical_diagnosis,
                stale_sections,
                SECTION_TITLES,
                doc.defaults_in_use,
                DEFAULT_LABELS,
            ),
        ]
        return SystemView(
            nodules=nodules, report=doc, issues=issues, rules_version=self.rules.rules_version
        )

    def field_definitions(self) -> dict[str, Any]:
        """Labels, options, layout and categories, all from the pack ontology."""
        onto = self.ontology
        out = {}
        for key, field in onto.fields.items():
            options = [
                {"value": value, "label": v.label, "acr_term": v.acr, "points": None}
                for value, v in onto.values_of(key).items()
            ]
            definition: dict[str, Any] = {
                "key": key,
                "kind": field.kind.value,
                "acr_category": None,
                "label": field.label,
                "options": options if field.kind in (FieldKind.CHOICE, FieldKind.MULTI) else [],
                "unit": unit_of(key, field.kind.value),
            }
            if field.kind is FieldKind.DIMS:
                definition["axes"] = [
                    {"key": axis, "label": LUNG_AXIS_LABELS[axis]} for axis in LONG_SHORT_AXES
                ]
            if key in YES_NO_FIELDS:
                definition["yes_no"] = True
            out[key] = definition
        categories = [
            {"code": c.code, "label": c.label, "management": " ".join(c.management.split())}
            for c in onto.categories()
        ]
        return {
            "fields": out,
            "layout": layout_of(onto.fields),
            "acr_reference": onto.standard.reference,
            "rules_version": self.rules.rules_version,
            "ontology_version": self.ontology_version,
            "constraints": [
                {"id": c.get("id"), "severity": c.get("severity"), "source": c.get("source")}
                for c in onto.constraints
            ],
            "default_phrases": {key: DEFAULT_PHRASES[key] for key in EDITABLE_PHRASES},
            "default_labels": dict(EDITABLE_PHRASES),
            "lungrads": {
                "category_path": CATEGORY_PATH,
                "s_path": S_PATH,
                "categories": categories,
                # what the codes of the result say; `s_reasons` and `missing` are field paths
                "texts": {
                    "notices": {
                        **NOTICE_TEXTS,
                        **NOTICE_TEXTS_OF.get(self.rules.rules_version, {}),
                    },
                    "zero_reasons": ZERO_REASON_TEXTS,
                    "awaiting_review": {
                        row["id"]: row["label"]
                        for row in onto.assessment.get("awaiting_review") or []
                    },
                },
            },
        }
