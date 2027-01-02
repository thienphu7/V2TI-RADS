"""Report case use cases: cases, transcript, physician decisions, signing.

Only physician input is stored; everything derived is rebuilt on every read (``derivation``), so
the editor, the reminders and the printed report can never disagree. What a form means is asked
of its RADS system (``services/rads``); nothing here knows which one it is.
"""

import contextlib
import functools
import logging
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import ParamSpec, TypeVar

from app.core.errors import (
    FinalizationBlockedError,
    InvalidFieldError,
    PatientNotFoundError,
    ReportChangedError,
    ReportFinalizedError,
    ReportNotFinalizedError,
    ReportNotFoundError,
    ReportTemplateMissingError,
    SegmentNotFoundError,
    TemplateNotFoundError,
    VoiceProfileNotFoundError,
)
from app.domain.common.fields import is_valid_value, manual_anchor, nodule_path_parts
from app.domain.common.formatting import is_plain
from app.domain.common.issues import nodule_label
from app.domain.tirads.rules import TiradsRules
from app.forms import FormPack, FormRegistry, builtin_forms, load_form_packs
from app.messages.vi import AUDIT, SECTION_TITLES
from app.schemas.assessment import Severity, TrStatus
from app.schemas.findings import FieldStatus, Override
from app.schemas.formatting import FormattedLine
from app.schemas.forms import FormStandard, FormSummary
from app.schemas.reports import (
    ConfirmationKind,
    NewEvent,
    Order,
    OverrideWrite,
    PatientStudy,
    ReportCreate,
    ReportEvent,
    ReportRead,
    ReportStatus,
    ReportSummary,
    ReportUpdate,
    SegmentSource,
    SlmRecord,
    StoredReport,
    TemplateSwitch,
    TranscriptSegment,
)
from app.schemas.templates import AnyTemplate, AnyTemplateWrite, ReportTemplate
from app.schemas.voice_profiles import VoiceProfileRef
from app.services.interfaces import Extractor, ReportStore
from app.services.rads.base import (
    DATA_EVENTS,
    SLM_EVENT,
    TRANSCRIPT_EVENTS,
    RadsSystem,
    SwitchCase,
)
from app.services.rads.registry import RadsContext, RadsRegistry
from app.services.reports.derivation import Derivation, freeze
from app.services.reports.legacy import LegacyReports
from app.services.reports.overrides import SPARE_NODULE_KEY, anchor_for, store_override
from app.services.reports.slm_answers import SlmAnswers, transcript_digest
from app.services.reports.templates import ReportTemplates
from app.services.slm import SlmRunner
from app.services.voice_profiles import VoiceProfileService

logger = logging.getLogger(__name__)

EDITABLE_SECTIONS = ("technique", "description", "conclusion")
SAVE_ATTEMPTS = 5

P = ParamSpec("P")
T = TypeVar("T")


def now() -> datetime:
    """Current UTC time."""
    return datetime.now(UTC)


def _field_title(system: RadsSystem, path: str, label_of: dict[int, str]) -> str:
    label = system.label(path)
    parts = nodule_path_parts(path)
    if parts is None:
        return label
    return f"{label_of.get(parts[0], nodule_label(parts[0]))} – {label}"  # noqa: RUF001


def again_if_changed(change: Callable[P, T]) -> Callable[P, T]:
    """Make a change again on the new version when another process saved the case meanwhile.

    One process never needs it: a change has no pause between its read and its write. A change
    that names the version it was made on fails on the second try, as it should.
    """

    @functools.wraps(change)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        for _ in range(SAVE_ATTEMPTS - 1):
            with contextlib.suppress(ReportChangedError):
                return change(*args, **kwargs)
        return change(*args, **kwargs)

    return wrapper


class ReportService:
    """Case management and the derivation pipeline."""

    def __init__(
        self,
        store: ReportStore,
        rules: TiradsRules,
        builtin_templates: dict[str, ReportTemplate],
        extractor: Extractor | None = None,
        clock: Callable[[], datetime] = now,
        voices: VoiceProfileService | None = None,
        slm_sole_source: bool = True,
        forms: FormRegistry | None = None,
        allow_draft_forms: bool = False,
        tirads_prompt_version: str = "v2",
    ) -> None:
        """Wire the service to its store, the RADS systems and the voice profiles.

        ``rules``, ``builtin_templates``, ``extractor`` and ``tirads_prompt_version`` are the
        TI-RADS system's (``extractor`` None: its own rules); a form pack brings its own.
        ``slm_sole_source`` (ADR 0011): the SLM answer alone fills the draft; the rules' values
        are shown only while the SLM is off or after it failed. False: the rules fill its gaps.
        ``forms``: the enabled forms (V2R_FORMS); None = TI-RADS alone.
        ``allow_draft_forms``: reports of a draft pack (version ``*-draft``) may be signed; only
        outside hospital deployments (owner decision 7, 2026-12-09).
        """
        self._store = store
        self._now = clock
        self._voices = voices
        self._forms = forms or builtin_forms()
        context = RadsContext(
            forms_root=self._forms.root,
            tirads_rules=rules,
            tirads_prompt_version=tirads_prompt_version,
            tirads_templates=builtin_templates,
            tirads_extractor=extractor,
            slm_sole_source=slm_sole_source,
        )
        self._systems = RadsRegistry(context, self._forms.ids)
        self._templates = ReportTemplates(store, self._systems)
        self._slm = SlmAnswers()
        self._derivation = Derivation(
            store, self._systems, self._templates, self._slm, voices, allow_draft_forms
        )
        self._legacy = LegacyReports(store, self._systems, self._templates, self._derivation)

    def use_slm(self, runner: SlmRunner | None) -> None:
        """Let the LLM read the dictation once it ends (None: off)."""
        self._slm.runner = runner

    @property
    def systems(self) -> RadsRegistry:
        """The RADS systems by form id."""
        return self._systems

    def _system(self, report: StoredReport) -> RadsSystem:
        return self._systems.of_report(report.form_id)

    def list_forms(self) -> list[FormSummary]:
        """The forms a new report can be made with, the default first."""
        default = self._forms.default.id
        return [
            FormSummary(
                id=p.id,
                version=p.version,
                title=p.title,
                classification=p.classification,
                standard=FormStandard(**p.standard.model_dump()),
                modality=p.modality,
                default=p.id == default,
            )
            for p in self._forms.packs()
        ]

    # -- templates -------------------------------------------------------------
    def form(self, form_id: str | None = None) -> FormPack:
        """An enabled form, or the default one when none is named."""
        return self._forms.get(form_id) if form_id else self._forms.default

    def readable_form(self, form_id: str | None = None) -> FormPack:
        """A form reports can be shown with: an enabled one, or one no longer offered.

        A report keeps the form it was made with when new reports get another (ADR 0015).
        """
        if form_id is None or form_id in self._forms.ids or form_id not in self._systems:
            return self.form(form_id)
        return load_form_packs(self._forms.root, [form_id]).default

    def list_templates(self, form_id: str | None = None) -> list[AnyTemplate]:
        """Built-in templates first, then custom ones; only those of ``form_id`` when named.

        A form pack's own templates are listed after the others.
        """
        if form_id is None:
            enabled = set(self._forms.ids)
            return [t for t in self._templates.all() if t.form_id in enabled]
        return self._templates.of_form(self.readable_form(form_id).id)

    def get_template(self, template_id: str) -> AnyTemplate:
        """One template, of any form (creating a report checks that its form is enabled)."""
        return self._templates.get(template_id)

    def save_template(self, body: AnyTemplateWrite, template_id: str | None = None) -> AnyTemplate:
        """Create a custom template, or update one (built-ins are read-only)."""
        return self._templates.save(body, template_id)

    def delete_template(self, template_id: str) -> None:
        """Remove a custom template; reports that use it keep their copy of it."""
        self._templates.delete(template_id)

    # -- reports of earlier versions -------------------------------------------
    def freeze_legacy_finalized_templates(self) -> int:
        """See ``LegacyReports.freeze_templates``."""
        return self._legacy.freeze_templates()

    def freeze_legacy_finalized_extractions(self) -> int:
        """See ``LegacyReports.freeze_extractions``."""
        return self._legacy.freeze_extractions()

    def freeze_legacy_finalized_views(self) -> int:
        """See ``LegacyReports.freeze_views``."""
        return self._legacy.freeze_views()

    # -- cases -----------------------------------------------------------------
    def _load(self, report_id: str, seen: int | None = None) -> StoredReport:
        """The stored case; ``seen`` is the version the client made its change on, if it said so."""
        report = self._store.get_report(report_id)
        if report is None:
            raise ReportNotFoundError(f"Report {report_id} not found")
        if seen is not None and seen != report.version:
            raise ReportChangedError(
                "The report changed since it was read", {"version": report.version}
            )
        return report

    def _load_draft(self, report_id: str, seen: int | None = None) -> StoredReport:
        report = self._load(report_id, seen)
        if report.status is ReportStatus.FINALIZED:
            raise ReportFinalizedError("Report is finalized; reopen it to edit")
        return report

    def _save(
        self,
        report: StoredReport,
        kind: str,
        summary: str,
        payload: dict[str, object] | None = None,
        before: Sequence[NewEvent] = (),
    ) -> ReportRead:
        """Store a change with its audit entries (``before``: those that precede it)."""
        report.updated_at = self._now()
        if kind in DATA_EVENTS:
            report.state.data_revision += 1
        if report.status is ReportStatus.DRAFT or kind == "finalized":
            self._templates.keep_copy(report)
        switched = self._switch_to_nodule_template(report, kind)
        events = [*before, NewEvent(kind=kind, summary=summary, payload=payload)]
        if switched:
            events.append(self._switched_event(report))
        self._store.save_report(report, events)
        if kind in TRANSCRIPT_EVENTS:
            self._slm.request(report)
        return self.view(report)

    def _switched_event(self, report: StoredReport) -> NewEvent:
        tpl = self._templates.of(report)
        summary = AUDIT["template_switched"].format(template=tpl.name)
        return NewEvent(kind="template_switched", summary=summary)

    def _switch_to_nodule_template(self, report: StoredReport, kind: str) -> bool:
        """Move a normal-template case to the nodule template once it has a nodule.

        The report's system says when that is and which template it moves to. Only for a first
        examination (no earlier completed study of the patient), and never again after the
        physician undid it or picked a template themselves.
        """
        state = report.state
        if state.template_switch_declined or state.template_switch is not None:
            return False
        to_id = self._system(report).switch_target(
            SwitchCase(
                trigger=kind,
                template_id=report.template_id,
                template=lambda: self._templates.of(report),
                dictation=self._derivation.dictation(report),
                nodule_ids=lambda: self._derivation.findings(report).ids,
            )
        )
        if to_id is None:
            return False
        if any(
            r.id != report.id and r.patient_id == report.patient_id and r.finalized_at is not None
            for r in self._store.list_reports()
        ):
            return False
        state.template_switch = TemplateSwitch(
            from_template_id=report.template_id, to_template_id=to_id, at=self._now()
        )
        report.template_id = to_id
        return True

    def create(self, body: ReportCreate) -> ReportRead:
        """Open a new draft case."""
        form = self.form(body.form_id)
        if self._store.get_patient(body.patient_id) is None:
            raise PatientNotFoundError(f"Patient {body.patient_id} not found")
        if self.get_template(body.template_id).form_id != form.id:
            raise TemplateNotFoundError(f"Template {body.template_id} is not a {form.id} template")
        ts = self._now()
        order = body.order or Order(ordered_at=ts)
        report = StoredReport(
            id=str(uuid.uuid4()),
            patient_id=body.patient_id,
            template_id=body.template_id,
            form_id=form.id,
            form_version=form.version,
            created_at=ts,
            updated_at=ts,
            order=order,
        )
        return self._save(report, "created", AUDIT["created"])

    def get(self, report_id: str) -> ReportRead:
        """Full case view (asks the SLM to read the transcript if it has not yet)."""
        report = self._load(report_id)
        self._slm.request(report)
        return self.view(report)

    def list_reports(self, form_id: str | None = None) -> list[ReportSummary]:
        """Case list rows; only those made with ``form_id`` when named."""
        only = self.form(form_id).id if form_id else None
        rows = []
        for report in self._store.list_reports():
            if only is not None and report.form_id != only:
                continue
            # findings and levels do not need the template, so a report whose template is gone
            # still has its row; only its text cannot be rebuilt
            found = self._derivation.row(report)
            # a provisional level is a lower bound, shown as "≥TR4"
            levels = [
                ("≥" if a.tr_status is not TrStatus.COMPLETE else "") + a.tr_level
                for a in found.nodules.values()
                if a.tr_level
            ]
            rows.append(
                ReportSummary(
                    id=report.id,
                    status=report.status,
                    patient=self._derivation.patient_of(report),
                    template_id=report.template_id,
                    form_id=report.form_id,
                    form_version=report.form_version,
                    created_at=report.created_at,
                    updated_at=report.updated_at,
                    finalized_at=report.finalized_at,
                    printed_at=report.printed_at,
                    order=report.order,
                    nodule_count=len(found.nodules),
                    highest_tr=max(levels, key=lambda t: t[-1], default=None),
                    category=found.exam.category,
                    s=found.exam.s,
                )
            )
        return rows

    @again_if_changed
    def update(self, report_id: str, body: ReportUpdate, seen: int | None = None) -> ReportRead:
        """Change template, order details or signatories."""
        report = self._load_draft(report_id, seen)
        changes = []
        if body.template_id is not None and body.template_id != report.template_id:
            own = self._templates.of_form(report.form_id)
            tpl = next((t for t in own if t.id == body.template_id), None)
            if tpl is None:
                raise TemplateNotFoundError(
                    f"Template {body.template_id} is not a {report.form_id} template"
                )
            # a template the physician picks is final: no automatic switch after it
            switch = report.state.template_switch
            report.state.template_switch = None
            report.state.template_switch_declined = True
            if switch is not None and tpl.id == switch.from_template_id:
                changes.append(AUDIT["update_undo_switch"])
            report.template_id = tpl.id
            changes.append(AUDIT["update_template"].format(template=tpl.name))
        if body.order is not None:
            report.order = body.order
            changes.append(AUDIT["update_order"])
        if body.doctor_name is not None:
            report.state.doctor_name = body.doctor_name
            changes.append(AUDIT["update_doctor"])
        if body.typist_name is not None:
            report.state.typist_name = body.typist_name
            changes.append(AUDIT["update_typist"])
        if body.history is not None:
            report.state.history = body.history
            changes.append(AUDIT["update_history"])
        return self._save(report, "updated", "; ".join(changes).capitalize() or AUDIT["updated"])

    # -- transcript ------------------------------------------------------------
    @again_if_changed
    def add_segment(
        self,
        report_id: str,
        text: str,
        source: SegmentSource,
        engine: str | None = None,
        started_at: datetime | None = None,
        ended_at: datetime | None = None,
        profile_id: str | None = None,
        user_id: str | None = None,
        dictation: str | None = None,
        audio_end: int | None = None,
    ) -> ReportRead:
        """Append a final utterance (ASR) or a typed line, read with ``profile_id`` if given.

        ``user_id`` is the signed-in user; the profile must be theirs. ``dictation`` and
        ``audio_end`` say where the line comes from (see ``dictated_until``).
        """
        report = self._load_draft(report_id)
        voice = self._voice_ref(profile_id, user_id)
        text = text.strip()
        ts = started_at or self._now()
        seg = TranscriptSegment(
            id=uuid.uuid4().hex[:12],
            text=text,
            original_text=text,
            source=source,
            engine=engine,
            started_at=ts,
            ended_at=ended_at,
            dictation=dictation,
            audio_end=audio_end,
        )
        report.state.transcript.append(seg)
        before = self._use_voice(report, voice)
        who = AUDIT["source_asr"] if source is SegmentSource.ASR else AUDIT["source_typed"]
        summary = AUDIT["segment_added"].format(source=who, text=text[:80])
        return self._save(report, "segment_added", summary, before=before)

    @again_if_changed
    def edit_segment(
        self,
        report_id: str,
        segment_id: str,
        text: str,
        profile_id: str | None = None,
        user_id: str | None = None,
        seen: int | None = None,
    ) -> ReportRead:
        """Correct a transcript line; the ASR original is kept."""
        report = self._load_draft(report_id, seen)
        voice = self._voice_ref(profile_id, user_id)
        seg = next((s for s in report.state.transcript if s.id == segment_id), None)
        if seg is None:
            raise SegmentNotFoundError(f"Segment {segment_id} not found")
        before = self._use_voice(report, voice)
        old = seg.text
        seg.text = text.strip()
        seg.edited = seg.text != seg.original_text
        summary = AUDIT["segment_edited"].format(old=old[:60], new=seg.text[:60])
        return self._save(report, "segment_edited", summary, before=before)

    def _voice_ref(
        self, profile_id: str | None, user_id: str | None = None
    ) -> VoiceProfileRef | None:
        """Latest version of the profile dictation continues with; unknown ids are an error."""
        if profile_id is None:
            return None
        if self._voices is None:
            raise VoiceProfileNotFoundError(f"Voice profile {profile_id} not found")
        return self._voices.current(profile_id, user_id)

    def _use_voice(self, report: StoredReport, voice: VoiceProfileRef | None) -> list[NewEvent]:
        """Read this draft with ``voice`` from now on; returns the audit entry of a change."""
        if voice is None or voice == report.state.voice_profile or self._voices is None:
            return []
        report.state.voice_profile = voice
        name = self._voices.get(voice.id, voice.version).name
        summary = AUDIT["voice_profile"].format(name=name, version=voice.version)
        return [NewEvent(kind="voice_profile", summary=summary, payload=voice.model_dump())]

    @again_if_changed
    def delete_segment(
        self, report_id: str, segment_id: str, seen: int | None = None
    ) -> ReportRead:
        """Remove a transcript line."""
        report = self._load_draft(report_id, seen)
        before = len(report.state.transcript)
        report.state.transcript = [s for s in report.state.transcript if s.id != segment_id]
        if len(report.state.transcript) == before:
            raise SegmentNotFoundError(f"Segment {segment_id} not found")
        return self._save(report, "segment_deleted", AUDIT["segment_deleted"])

    # -- physician decisions ---------------------------------------------------
    @again_if_changed
    def set_override(
        self, report_id: str, path: str, body: OverrideWrite, seen: int | None = None
    ) -> ReportRead:
        """Store the physician's value for a field; later dictation never replaces it.

        A value on a nodule is tied to that nodule's anchor, so it stays with the nodule when
        sentences are edited or deleted and never lands on another one.
        """
        report = self._load_draft(report_id, seen)
        value = None if body.unknown else body.value
        if not is_valid_value(path, value, self._system(report).registry) or (
            value is None and not body.unknown
        ):
            raise InvalidFieldError(f"Invalid value for {path}", {"path": path})
        if path.endswith("._added") and value is True:
            # the id in the path is the client's guess; the server allocates manual ids
            return self.add_nodule(report_id)
        extraction, _, resolved = self._derivation.derive(report)
        anchor = anchor_for(path, extraction, resolved, body.nodule_anchor)
        view = self.view(report)
        current = view.fields.get(path)
        store_override(
            report.state.overrides,
            path,
            Override(
                value=value,
                at=self._now().isoformat(),
                suggestion=current.suggestion if current else None,
                anchor=anchor,
            ),
            resolved,
        )
        label_of = {n.id: nodule_label(n.index, n.non_mass) for n in view.nodules}
        system = self._system(report)
        if path.endswith("._added"):
            summary = AUDIT["nodule_added"]
        elif path.endswith("._removed"):
            nodule = label_of.get(int(path.split(".")[1]), nodule_label(0))
            summary = AUDIT["nodule_removed"].format(nodule=nodule)
        else:
            summary = AUDIT["override"].format(
                field=_field_title(system, path, label_of), value=system.describe(path, value)
            )
            if (
                current is not None
                and current.suggestion is not None
                and current.suggestion != value
            ):
                suggested = system.describe(path, current.suggestion)
                summary += AUDIT["override_suggested"].format(value=suggested)
        return self._save(report, "override", summary, {"path": path, "value": value})

    @again_if_changed
    def clear_override(
        self,
        report_id: str,
        path: str,
        nodule_anchor: str | None = None,
        seen: int | None = None,
    ) -> ReportRead:
        """Drop the physician value so the field follows dictation again.

        Only the value that applies to ``path`` now is dropped: a value kept under the same
        number for a nodule that has left the transcript stays (and keeps its reminder).
        """
        report = self._load_draft(report_id, seen)
        extraction, _, resolved = self._derivation.derive(report)
        if nodule_anchor is not None:
            anchor_for(path, extraction, resolved, nodule_anchor)
        overrides = report.state.overrides
        for stored in [k for k, cur in resolved.stored_to_current.items() if cur == path]:
            overrides.pop(stored, None)
        return self._save(report, "override_cleared", AUDIT["override_cleared"].format(path=path))

    @again_if_changed
    def add_nodule(self, report_id: str) -> ReportRead:
        """Add a nodule by hand, with an id from its own never-reused range."""
        report = self._load_draft(report_id)
        state = report.state
        manual = [
            parts[0]
            for path in state.overrides
            if (parts := nodule_path_parts(path)) is not None
            and parts[1] == "_added"
            and parts[0] < SPARE_NODULE_KEY
        ]
        nid = max(state.next_manual_nodule_id, max(manual, default=0) + 1)
        state.next_manual_nodule_id = nid + 1
        path = f"nodules.{nid}._added"
        state.overrides[path] = Override(
            value=True, at=self._now().isoformat(), anchor=manual_anchor(nid)
        )
        return self._save(report, "override", AUDIT["nodule_added"], {"path": path, "value": True})

    @again_if_changed
    def confirm(
        self, report_id: str, kind: ConfirmationKind, seen: int | None = None
    ) -> ReportRead:
        """Accept every pending suggestion, or every default phrase in use."""
        report = self._load_draft(report_id, seen)
        view = self.view(report)
        ts = self._now().isoformat()
        if kind is ConfirmationKind.SUGGESTIONS:
            extraction, _, resolved = self._derivation.derive(report)
            pending = [s for s in view.fields.values() if s.status is FieldStatus.SUGGESTED]
            for st in pending:
                store_override(
                    report.state.overrides,
                    st.path,
                    Override(
                        value=st.value,
                        at=ts,
                        suggestion=st.suggestion,
                        anchor=anchor_for(st.path, extraction, resolved),
                    ),
                    resolved,
                )
            summary = AUDIT["confirmed_suggestions"].format(count=len(pending))
        else:
            keys = view.report.defaults_in_use
            report.state.confirmed_defaults = sorted({*report.state.confirmed_defaults, *keys})
            labels = self._system(report).default_labels(self._templates.of(report))
            summary = AUDIT["confirmed_defaults"].format(
                items=", ".join(labels.get(k, k) for k in keys)
            )
        return self._save(report, "confirmed", summary)

    @again_if_changed
    def set_section_edit(
        self,
        report_id: str,
        key: str,
        text: str,
        seen: int | None = None,
        lines: Sequence[FormattedLine] | None = None,
    ) -> ReportRead:
        """Replace a section with the physician's own text (stops auto-update).

        ``lines`` is the same text with its formatting; without it the section has none.
        """
        report = self._load_draft(report_id, seen)
        if key == "diagnosis":
            report.order.clinical_diagnosis = text.strip()
            return self._save(report, "section_edited", AUDIT["diagnosis_edited"])
        if key not in EDITABLE_SECTIONS:
            raise InvalidFieldError(f"Unknown section {key}", {"section": key})
        report.state.section_edits[key] = text
        report.state.section_formats.pop(key, None)
        if lines and not is_plain(lines):
            report.state.section_formats[key] = list(lines)
        report.state.section_edited_rev[key] = report.state.data_revision
        summary = AUDIT["section_edited"].format(section=SECTION_TITLES[key])
        return self._save(report, "section_edited", summary)

    @again_if_changed
    def clear_section_edit(self, report_id: str, key: str, seen: int | None = None) -> ReportRead:
        """Return a section to the generated text."""
        report = self._load_draft(report_id, seen)
        report.state.section_edits.pop(key, None)
        report.state.section_formats.pop(key, None)
        report.state.section_edited_rev.pop(key, None)
        summary = AUDIT["section_restored"].format(section=SECTION_TITLES.get(key, key))
        return self._save(report, "section_restored", summary)

    # -- lifecycle -------------------------------------------------------------
    @again_if_changed
    def finalize(self, report_id: str, seen: int | None = None) -> ReportRead:
        """Sign the report: pending suggestions are confirmed; errors block signing.

        ``seen`` is the version the physician read. A case that moved on since then is not
        signed: its new values would be confirmed without having been on the screen.
        """
        report = self._load_draft(report_id, seen)
        view = self.view(report)
        errors = [i for i in view.issues if i.severity is Severity.ERROR]
        if errors:
            raise FinalizationBlockedError(
                "Report has errors", {"issues": [i.model_dump() for i in errors]}
            )
        ts = self._now()
        extraction, _, resolved = self._derivation.derive(report)
        for st in view.fields.values():
            if st.status is FieldStatus.SUGGESTED:
                store_override(
                    report.state.overrides,
                    st.path,
                    Override(
                        value=st.value,
                        at=ts.isoformat(),
                        suggestion=st.suggestion,
                        anchor=anchor_for(st.path, extraction, resolved),
                    ),
                    resolved,
                )
        report.state.confirmed_defaults = sorted(
            {*report.state.confirmed_defaults, *view.report.defaults_in_use}
        )
        report.state.finalized_extraction = freeze(extraction)
        report.state.volumes_dictated = True
        report.state.lymph_impression_printed = True
        report.status = ReportStatus.FINALIZED
        report.finalized_at = ts
        self._templates.keep_copy(report)  # as _save does; the view is built from it
        report.state.finalized_view = self._derivation.build(report)
        warnings = sum(1 for i in view.issues if i.severity is Severity.WARNING)
        return self._save(report, "finalized", AUDIT["finalized"].format(warnings=warnings))

    @again_if_changed
    def reopen(self, report_id: str, seen: int | None = None) -> ReportRead:
        """Return a finalized report to draft for editing."""
        report = self._load(report_id, seen)
        report.status = ReportStatus.DRAFT
        report.finalized_at = None
        report.state.finalized_extraction = None  # the draft is read with the current rules
        report.state.finalized_view = None
        report.printed_at = None  # the printed copy no longer matches once edited
        return self._save(report, "reopened", AUDIT["reopened"])

    @again_if_changed
    def mark_printed(self, report_id: str, seen: int | None = None) -> ReportRead:
        """Record that the completed report was sent to the printer."""
        report = self._load(report_id, seen)
        if report.status is not ReportStatus.FINALIZED:
            raise ReportNotFinalizedError("Complete the report before printing")
        report.printed_at = self._now()
        return self._save(report, "printed", AUDIT["printed"])

    def patient_studies(self, patient_id: str) -> list[PatientStudy]:
        """All ultrasound reports of a patient, newest order first."""
        if self._store.get_patient(patient_id) is None:
            raise PatientNotFoundError(f"Patient {patient_id} not found")
        names = {t.id: t.name for t in self.list_templates()}
        studies = []
        for report in self._store.list_reports():
            if report.patient_id != patient_id:
                continue
            found = self._derivation.row(report)
            levels = [a.tr_level for a in found.nodules.values() if a.tr_level]
            try:
                sections = self.view(report).report.sections
                conclusion = next(s for s in sections if s.key == "conclusion")
                lines = [line.text for line in conclusion.lines]
            except ReportTemplateMissingError:
                lines = []  # its signed conclusion cannot be rebuilt
            studies.append(
                PatientStudy(
                    id=report.id,
                    status=report.status,
                    ordered_at=report.order.ordered_at,
                    finalized_at=report.finalized_at,
                    printed_at=report.printed_at,
                    order_name=report.order.order_name,
                    template_name=names.get(report.template_id, report.template_id),
                    form_id=report.form_id,
                    nodule_count=len(found.nodules),
                    highest_tr=max(levels, key=lambda t: t[-1], default=None),
                    conclusion=lines,
                    category=found.exam.category,
                    s=found.exam.s,
                )
            )
        return sorted(studies, key=lambda s: s.ordered_at, reverse=True)

    def events(self, report_id: str) -> list[ReportEvent]:
        """Audit trail."""
        self._load(report_id)
        return self._store.list_events(report_id)

    def view(self, report: StoredReport) -> ReportRead:
        """The case view; a finalized report shows what was signed, a draft is rebuilt."""
        return self._derivation.view(report)

    # -- SLM ---------------------------------------------------------------------
    def keyterms(self, report_id: str) -> Sequence[str]:
        """Words of the report's form, for a cloud speech engine."""
        return self._system(self._load(report_id)).keyterms()

    def dictated_until(self, report_id: str, dictation: str) -> int:
        """Position in this dictation's audio up to which its lines are in the report."""
        report = self._load(report_id)
        ends = (s.audio_end for s in report.state.transcript if s.dictation == dictation)
        return max((e for e in ends if e is not None), default=0)

    def begin_dictation(self, report_id: str) -> None:
        """A dictation session opened on the case: hold the LLM until it ends."""
        self._slm.begin_dictation(report_id)

    def end_dictation(self, report_id: str) -> None:
        """A dictation session closed: once none is left, read the whole dictation now."""
        if not self._slm.end_dictation(report_id):
            return
        report = self._store.get_report(report_id)
        if report is not None:
            self._slm.request(report, delay_s=0.0)

    @again_if_changed
    def store_slm_result(self, report_id: str, record: SlmRecord) -> None:
        """Keep an SLM answer with its case, unless the transcript changed while it ran.

        An answer that arrives after the case was signed is not used (a finalized report never
        changes), but the case history says so: the physician signed without the AI's reading.
        """
        report = self._store.get_report(report_id)
        if report is None:
            return
        current = transcript_digest(report) == record.transcript_hash
        result = (
            AUDIT["slm_error"].format(code=record.error_code)
            if record.error_code
            else AUDIT["slm_done"].format(seconds=record.duration_s)
        )
        if report.status is not ReportStatus.DRAFT:
            if current:
                logger.info("SLM answer for %s arrived after finalization; not used", report.id)
                self._store.add_event(
                    report.id,
                    "slm_discarded",
                    AUDIT["slm_discarded"].format(model=record.model, result=result),
                    {"request_version": record.request_version, "error": record.error_message},
                )
            return
        if not current:
            return
        report.state.slm = record
        events = [
            NewEvent(
                kind=SLM_EVENT,
                summary=AUDIT["slm_extracted"].format(model=record.model, result=result),
                payload={"request_version": record.request_version, "error": record.error_message},
            )
        ]
        if self._switch_to_nodule_template(report, SLM_EVENT):
            events.append(self._switched_event(report))
        self._store.save_report(report, events)
