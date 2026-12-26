"""From stored input to the case view, for any RADS system.

Recomputed on every read: transcript -> suggestions (the system's reading) -> merge with the
physician's values -> the system's score -> its report and checks. A finalized report shows what
was signed instead.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.core.errors import PatientNotFoundError
from app.domain.common.extraction_result import ExtractionResult
from app.domain.common.fields import ResolvedOverrides, merge, resolve_overrides
from app.domain.common.issues import draft_form_issue
from app.domain.tirads.dictation.lexicon import CompiledRule
from app.schemas.assessment import NoduleAssessment
from app.schemas.reports import (
    FinalizedView,
    FrozenExtraction,
    Patient,
    ReportRead,
    ReportStatus,
    SlmState,
    SlmStatus,
    StoredReport,
)
from app.schemas.templates import AnyTemplate
from app.services.interfaces import ReportStore
from app.services.rads.base import Dictation, ExamCategory, Findings
from app.services.rads.registry import RadsRegistry
from app.services.reports.overrides import bind_legacy_overrides, orphan_issues
from app.services.reports.slm_answers import SlmAnswers, is_waiting, transcript_digest
from app.services.reports.templates import ReportTemplates
from app.services.voice_profiles import VoiceProfileService


def freeze(extraction: ExtractionResult) -> FrozenExtraction:
    """The extraction as a signed report keeps it."""
    return FrozenExtraction(
        suggestions=dict(extraction.suggestions),
        nodule_ids=list(extraction.nodule_ids),
        nodule_evidence=dict(extraction.nodule_evidence),
        nodule_anchors=dict(extraction.nodule_anchors),
    )


def _thaw(frozen: FrozenExtraction) -> ExtractionResult:
    return ExtractionResult(
        suggestions=dict(frozen.suggestions),
        nodule_ids=list(frozen.nodule_ids),
        nodule_evidence=dict(frozen.nodule_evidence),
        nodule_anchors=dict(frozen.nodule_anchors),
    )


def _parts(view: FinalizedView) -> dict[str, Any]:
    """The derived part of a view by field, without copying the values."""
    return {name: getattr(view, name) for name in FinalizedView.model_fields}


@dataclass(frozen=True)
class RowFacts:
    """What a case-list row shows of the findings."""

    nodules: Mapping[int, NoduleAssessment]
    exam: ExamCategory


class Derivation:
    """Builds the view of a case from what is stored."""

    def __init__(
        self,
        store: ReportStore,
        systems: RadsRegistry,
        templates: ReportTemplates,
        slm: SlmAnswers,
        voices: VoiceProfileService | None,
        allow_draft_forms: bool,
    ) -> None:
        """Wire the steps; ``allow_draft_forms``: see ``ReportService``."""
        self._store = store
        self._systems = systems
        self._templates = templates
        self._slm = slm
        self._voices = voices
        self._allow_draft = allow_draft_forms

    def patient_of(self, report: StoredReport) -> Patient:
        """The patient, with the history answered during this examination."""
        patient = self._store.get_patient(report.patient_id)
        if patient is None:
            raise PatientNotFoundError(f"Patient {report.patient_id} not found")
        if report.state.history is not None:
            # history answered during this examination replaces the record for this report
            patient = patient.model_copy(update={"history": report.state.history})
        return patient

    def dictation(self, report: StoredReport) -> Dictation:
        """The transcript as the report's system reads it."""

        def voice_rules() -> list[CompiledRule]:
            """Rules of the profile version this report recorded (none without one)."""
            return self._voices.rules_for(report.state.voice_profile) if self._voices else []

        frozen = report.state.finalized_extraction
        signed = report.status is ReportStatus.FINALIZED and frozen is not None
        return Dictation(
            transcript=report.state.transcript,
            digest=transcript_digest(report),
            voice_rules=voice_rules,
            signed=_thaw(frozen) if signed and frozen else None,
        )

    def derive(self, report: StoredReport) -> tuple[ExtractionResult, SlmStatus, ResolvedOverrides]:
        """Extraction of the current transcript and the physician values that apply to it.

        A finalized report uses the extraction kept when it was signed, so a later lexicon,
        extraction or LLM-merge change never alters it; the LLM status is still reported.
        """
        system = self._systems.of_report(report.form_id)
        dictation = self.dictation(report)
        status, answer = self._slm.answer_for(report, system.answer)
        reading = system.read(dictation, answer, is_waiting(status))
        if status.state is SlmState.READY:
            status.filled = reading.filled
        extraction = dictation.signed or reading.extraction
        if report.status is ReportStatus.DRAFT:
            bind_legacy_overrides(report, extraction, lambda: self._store.list_events(report.id))
        resolved = resolve_overrides(report.state.overrides, extraction.nodule_anchors)
        return extraction, status, resolved

    def findings(self, report: StoredReport) -> Findings:
        """Findings and their score; the template plays no part in them."""
        system = self._systems.of_report(report.form_id)
        extraction, status, resolved = self.derive(report)
        fields, ids = merge(extraction, resolved.effective, system.registry)
        assessed = system.assess(
            report, lambda: self._store.get_patient(report.patient_id), fields, ids
        )
        return Findings(extraction, status, resolved, fields, ids, assessed)

    def row(self, report: StoredReport) -> RowFacts:
        """Nodule assessments and exam category: as signed, else computed now."""
        system = self._systems.of_report(report.form_id)
        kept = report.state.finalized_view
        if report.status is ReportStatus.FINALIZED and kept is not None:
            nodules = {n.id: n.assessment for n in kept.nodules}
            return RowFacts(nodules, system.exam_category(_parts(kept)))
        assessed = self.findings(report).assessed
        return RowFacts(assessed.nodules, system.exam_category(assessed.result))

    def view(self, report: StoredReport) -> ReportRead:
        """The case view; a finalized report shows what was signed, a draft is rebuilt."""
        patient, template_id = self.patient_of(report), report.template_id
        kept = report.state.finalized_view
        if report.status is ReportStatus.FINALIZED and kept is not None:
            _, slm_status, _ = self.derive(report)
        else:
            template = self._templates.of(report)
            template_id = template.id
            kept, slm_status = self._build(report, patient, template)
        state = report.state
        derived = {k: v for k, v in _parts(kept).items() if k in ReportRead.model_fields}
        return ReportRead(
            id=report.id,
            version=report.version,
            status=report.status,
            patient=patient,
            template_id=template_id,
            form_id=report.form_id,
            form_version=report.form_version,
            created_at=report.created_at,
            updated_at=report.updated_at,
            finalized_at=report.finalized_at,
            printed_at=report.printed_at,
            order=report.order,
            doctor_name=state.doctor_name,
            typist_name=state.typist_name,
            transcript=state.transcript,
            slm=slm_status,
            template_switch=state.template_switch,
            voice_profile=state.voice_profile,
            **derived,
        )

    def build(self, report: StoredReport) -> FinalizedView:
        """Rebuild everything derived from the stored physician input."""
        return self._build(report, self.patient_of(report), self._templates.of(report))[0]

    def _build(
        self, report: StoredReport, patient: Patient, template: AnyTemplate
    ) -> tuple[FinalizedView, SlmStatus]:
        system = self._systems.of_report(report.form_id)
        found = self.findings(report)
        built = system.build_view(report, patient, template, found, _stale_sections(report))
        issues = list(built.issues)
        if not self._allow_draft and report.form_version.endswith("draft"):
            issues.insert(0, draft_form_issue(report.form_id, report.form_version))
        issues += orphan_issues(system, report.state.overrides, found.resolved.orphaned)
        view = FinalizedView(
            fields=found.fields,
            nodules=built.nodules,
            issues=issues,
            checklist=[*issues, *built.done],
            report=built.report,
            extraction=built.extraction,
            rules_version=built.rules_version,
            **found.assessed.result,
        )
        return view, found.slm_status


def _stale_sections(report: StoredReport) -> list[str]:
    """Hand-edited sections older than the latest change of the findings."""
    state = report.state
    return [
        k
        for k, rev in state.section_edited_rev.items()
        if k in state.section_edits and state.data_revision > rev
    ]
