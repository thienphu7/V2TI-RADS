"""A made-up RADS system: what a new system has to write, at its smallest.

It exists to prove that a system can be added without editing shared code: the contract tests
register it in ``registry.FACTORIES`` and drive it through the same API as the real ones. Its
rule (a high-risk nodule is category 2, anything else 1) means nothing medically.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.domain.common.assessment import not_scored
from app.domain.common.extraction_result import ExtractionResult
from app.domain.common.fields import manual_anchor
from app.domain.common.formatting import edited_lines
from app.domain.common.issues import report_issues
from app.domain.common.registry import FieldRegistry, registry_from_pack
from app.forms import pack_folder, pack_ontology
from app.forms.extraction import form_extraction_request
from app.forms.keyterms import pack_keyterms
from app.forms.ontology import PackOntology
from app.schemas.assessment import ReportDocument, ReportLine, ReportSection, ReportSpan
from app.schemas.findings import Evidence, FieldState, FieldValue, Suggestion
from app.schemas.rads_result import ExamResult, LesionResult
from app.schemas.reports import NoduleView, Patient, StoredReport
from app.schemas.templates import AnyTemplate, AnyTemplateWrite, ReportTemplate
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

FAKE_FORM_ID = "fake-rads-1"
TITLES = {
    "diagnosis": "Diagnosis",
    "technique": "Technique",
    "description": "Description",
    "conclusion": "Conclusion",
}


class FakeAnswer(BaseModel):
    """The LLM's answer: values by field, and by key for each nodule."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["0.1"]
    fields: dict[str, dict[str, Any]]
    nodules: list[dict[str, Any]]


_ANSWER = AnswerSlot(FakeAnswer)


@dataclass(frozen=True)
class FakeSystem:
    """``RadsSystem`` for the made-up form."""

    ontology: PackOntology
    registry: FieldRegistry
    templates: Mapping[str, AnyTemplate]
    folder: Path
    form_id: str = FAKE_FORM_ID
    name: str = "FAKE-RADS"
    answer: AnswerSlot = _ANSWER
    custom_templates: bool = False
    template_copy_key: Literal["template_snapshot"] = "template_snapshot"

    @classmethod
    def load(cls, forms_root: Path) -> "FakeSystem":
        onto, _ = pack_ontology(forms_root, FAKE_FORM_ID)
        folder = pack_folder(forms_root, FAKE_FORM_ID)
        templates = [
            ReportTemplate.model_validate({**json.loads(p.read_text("utf-8")), "builtin": True})
            for p in sorted((folder / "templates").glob("*.json"))
        ]
        registry = registry_from_pack(onto, FAKE_FORM_ID)
        return cls(onto, registry, {t.id: t for t in templates}, folder)

    def custom_template(self, template_id: str, body: AnyTemplateWrite) -> AnyTemplate:
        raise AssertionError("its templates are the pack's")

    def default_labels(self, template: AnyTemplate) -> Mapping[str, str]:
        return {"section.organ": "organ"}

    def switch_target(self, case: SwitchCase) -> str | None:
        if case.trigger not in DATA_EVENTS | {SLM_EVENT} or case.template_id != "fake-normal":
            return None
        return "fake-nodule" if case.nodule_ids() else None

    def reader(self) -> LlmReader:
        request = form_extraction_request(self.ontology, self.folder, self.form_id)
        return LlmReader(request, self.answer)

    def keyterms(self) -> Sequence[str]:
        return pack_keyterms(self.ontology)

    def read(self, dictation: Dictation, answer: LlmAnswer | None, waiting: bool) -> Reading:
        if answer is None or waiting:
            return Reading(ExtractionResult({}, [], {}))
        assert isinstance(answer.content, FakeAnswer)
        last = dictation.transcript[-1]
        evidence = Evidence(
            segment_id=last.id, quote="", phrase="", rule="slm", rule_label="AI", source="slm"
        )
        nodules = dict(enumerate(answer.content.nodules, start=1))
        read = {
            **answer.content.fields,
            **{f"nodules.{i}.{k}": v for i, n in nodules.items() for k, v in n["fields"].items()},
        }
        found = {p: Suggestion(value=v["value"], evidence=evidence) for p, v in read.items()}
        ids = list(nodules)
        return Reading(
            ExtractionResult(
                found, ids, dict.fromkeys(ids, evidence), {i: f"slm:{last.id}:{i}" for i in ids}
            ),
            len(found),
        )

    def assess(
        self,
        report: StoredReport,
        patient: Callable[[], Patient | None],
        fields: dict[str, FieldState],
        ids: list[int],
    ) -> Assessed:
        high = any(fields[f"nodules.{i}.risk"].value == "high" for i in ids)
        category = "2" if high else "1"
        exam = ExamResult(
            category=category,
            computed_category=category,
            category_source="computed",
            complete=True,
            rules_version=self.ontology.standard.rules_version,
        )
        return Assessed({i: not_scored(i, ()) for i in ids}, {"result": exam})

    def exam_category(self, result: Mapping[str, Any]) -> ExamCategory:
        return ExamCategory(result["result"].category)

    def build_view(
        self,
        report: StoredReport,
        patient: Patient,
        template: AnyTemplate,
        found: Findings,
        stale_sections: list[str],
    ) -> SystemView:
        category = self.exam_category(found.assessed.result).category
        seen = [f"{self.label(p)}: {s.value}" for p, s in found.fields.items() if s.value]
        text = {
            "diagnosis": report.order.clinical_diagnosis,
            "technique": template.technique,
            "description": "; ".join(seen) or "nothing to report",
            "conclusion": f"FAKE-RADS {category}",
        }
        edits, formats = report.state.section_edits, report.state.section_formats
        sections = [
            ReportSection(
                key=key,
                title=TITLES[key],
                lines=edited_lines(edits[key], formats.get(key))
                if key in edits
                else [ReportLine(spans=[ReportSpan(text=line)])],
                edited=key in edits,
            )
            for key, line in text.items()
        ]
        pending = {"section.organ"} - set(report.state.confirmed_defaults)
        defaults = [] if seen else sorted(pending)
        anchors = found.extraction.nodule_anchors
        return SystemView(
            nodules=[
                NoduleView(
                    id=i,
                    index=n,
                    assessment=found.assessed.nodules[i],
                    anchor=anchors.get(i, manual_anchor(i)),
                    result=LesionResult(
                        category="2" if found.fields[f"nodules.{i}.risk"].value == "high" else "1"
                    ),
                )
                for n, i in enumerate(found.ids, start=1)
            ],
            report=ReportDocument(sections=sections, defaults_in_use=defaults),
            issues=report_issues(
                found.fields,
                report.order.clinical_diagnosis,
                stale_sections,
                TITLES,
                defaults,
                self.default_labels(template),
            ),
            rules_version=self.ontology.standard.rules_version,
        )

    def label(self, path: str) -> str:
        key = path if not path.startswith("nodules.") else "nodule." + path.split(".")[-1]
        return self.ontology.fields[key].label if key in self.ontology.fields else path

    def describe(self, path: str, value: FieldValue) -> str:
        return str(value)

    def field_definitions(self) -> dict[str, Any]:
        fields = {
            key: {"key": key, "kind": f.kind.value, "label": f.label, "options": [], "unit": None}
            for key, f in self.ontology.fields.items()
        }
        return {"fields": fields, "layout": {"sections": []}, "rules_version": "fake-rads-1"}
