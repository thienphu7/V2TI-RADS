"""Report case use cases and the derivation pipeline.

Pipeline (recomputed on every read): transcript -> extraction (suggestions + evidence) ->
merge with physician overrides -> ACR scoring -> report rendering -> completeness checks.
Only physician input is stored; everything derived is rebuilt, so the editor, the
reminders and the printed report can never disagree.
"""

import json
import logging
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from app.core.errors import (
    FinalizationBlockedError,
    InvalidFieldError,
    NoduleMovedError,
    PatientNotFoundError,
    ReportFinalizedError,
    ReportNotFinalizedError,
    ReportNotFoundError,
    ReportTemplateMissingError,
    SegmentNotFoundError,
    TemplateNotFoundError,
    TemplateReadOnlyError,
    VoiceProfileNotFoundError,
)
from app.domain.dictation.dictated_order import in_dictated_order
from app.domain.dictation.extraction import ExtractionResult, SegmentInput, extract
from app.domain.dictation.lexicon import CompiledRule
from app.domain.dictation.slm_merge import SlmSource, merge_slm
from app.domain.dictation.text import with_digits
from app.domain.findings.fields import (
    ResolvedOverrides,
    is_valid_value,
    manual_anchor,
    merge,
    nodule_path_parts,
    resolve_overrides,
    spec_for,
)
from app.domain.findings.registry import FieldRegistry
from app.domain.lungrads.assess import assess_exam
from app.domain.lungrads.checks import draft_form_issue, lung_issues, report_issues
from app.domain.lungrads.extraction import AnswerSegment, lung_extraction_result
from app.domain.lungrads.inputs import exam_input
from app.domain.lungrads.models import ExamAssessment
from app.domain.lungrads.view import LungResult, lung_view
from app.domain.report.lungrads import DEFAULT_LABELS as LUNG_DEFAULT_LABELS
from app.domain.report.lungrads import LungRadsSuggestion, LungReportContext, render_lung_report
from app.domain.report.lungrads_template import LungReportTemplate, LungTemplateKind
from app.domain.report.render import (
    SECTION_TITLES,
    ReportContext,
    default_labels,
    dims_list,
    render_report,
)
from app.domain.tirads.rules import TiradsRules, rules_from_ontology
from app.domain.tirads.scoring import (
    NoduleFeatures,
    assess,
    location_tags,
    not_scored,
    with_physician_level,
)
from app.domain.tirads.validation import (
    ReportFacts,
    check_nodule,
    check_report,
    completed_checks,
    nodule_label,
    orphaned_override_issue,
)
from app.forms import LUNGRADS_FORM_ID, TIRADS_FORM_ID, FormPack, FormRegistry, builtin_forms
from app.messages.vi import AUDIT, FIELD_LABELS, OPTION_LABELS, PATH_LABELS
from app.ontology import get_ontology
from app.schemas.assessment import Issue, NoduleAssessment, Severity, TrStatus
from app.schemas.extraction import TiradsExtraction
from app.schemas.findings import FieldState, FieldStatus, FieldValue, Override
from app.schemas.forms import FormStandard, FormSummary
from app.schemas.lungrads import LungRadsView
from app.schemas.reports import (
    ConfirmationKind,
    FinalizedView,
    FrozenExtraction,
    NoduleView,
    Order,
    OverrideWrite,
    Patient,
    PatientStudy,
    ReportCreate,
    ReportEvent,
    ReportRead,
    ReportStatus,
    ReportSummary,
    ReportUpdate,
    SegmentSource,
    SlmRecord,
    SlmState,
    SlmStatus,
    StoredReport,
    TemplateSwitch,
    TranscriptSegment,
)
from app.schemas.templates import AnyTemplate, ReportTemplate, TemplateKind, TemplateWrite
from app.schemas.voice_profiles import VoiceProfileRef
from app.services.interfaces import Extractor, ReportStore
from app.services.rads.base import RadsSystem
from app.services.rads.lungrads import LungRadsSystem
from app.services.rads.registry import RadsContext, RadsRegistry
from app.services.slm import SlmRunner, slm_input, transcript_hash
from app.services.voice_profiles import VoiceProfileService

EDITABLE_SECTIONS = ("technique", "description", "conclusion")
_DATA_EVENTS = {
    "segment_added",
    "segment_edited",
    "segment_deleted",
    "override",
    "override_cleared",
}
_TRANSCRIPT_EVENTS = {"segment_added", "segment_edited", "segment_deleted"}
# transcript changes that can renumber nodules (appending a segment never does)
_RENUMBERING_EVENTS = {"segment_edited", "segment_deleted"}
# a value saved before anchors existed whose nodule can no longer be proven
_UNVERIFIED_ANCHOR = "legacy:unverified"
# storage keys for values moved aside by _store_override: far above dictated (1, 2, ...) and
# hand-added (1000, ...) nodule ids, so they are never read as a current nodule's path
_SPARE_NODULE_KEY = 100_000
# a normal-template case moves here when the rules hear its first nodule
NODULE_TEMPLATE_ID = "nodule"


def now() -> datetime:
    """Current UTC time."""
    return datetime.now(UTC)


logger = logging.getLogger(__name__)


def load_rules(department_rules: bool = True) -> TiradsRules:
    """The rule set built from the configured ontology, with or without department rules."""
    rules = rules_from_ontology(get_ontology(), department_rules)
    applied = ", ".join(f"{r.id} ({r.level})" for r in rules.fna_always) or "none, pure ACR"
    logger.info("department FNA rules: %s", applied)
    return rules


def load_builtin_templates(directory: str) -> dict[str, ReportTemplate]:
    """Read built-in templates from data/templates/*.json."""
    out: dict[str, ReportTemplate] = {}
    for path in sorted(Path(directory).glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if "blocks" in raw:
            tpl = ReportTemplate.model_validate({**raw, "builtin": True})
            out[tpl.id] = tpl
    return out


def _features(fields: dict[str, FieldState], nid: int) -> NoduleFeatures:
    def v(key: str) -> FieldValue:
        st = fields.get(f"nodules.{nid}.{key}")
        return st.value if st else None

    foci = v("echogenic_foci")
    return NoduleFeatures(
        composition=_str(v("composition")),
        echogenicity=_str(v("echogenicity")),
        shape=_str(v("shape")),
        margin=_str(v("margin")),
        echogenic_foci=tuple(foci) if isinstance(foci, list) and foci else None,
        dimensions_mm=tuple(dims_list(v("size"))),
        predominant=_str(v("predominant")),
        locations=location_tags(_str(v("lobe")), _str(v("detail")), _str(v("margin"))),
    )


def is_non_mass(fields: dict[str, FieldState], nid: int) -> bool:
    """Whether the item is a non-mass lesion (no TI-RADS) rather than a nodule."""
    st = fields.get(f"nodules.{nid}.kind")
    return st is not None and st.value not in (None, "nodule")


def _assess(fields: dict[str, FieldState], nid: int, rules: TiradsRules) -> NoduleAssessment:
    if is_non_mass(fields, nid):
        return not_scored(nid, tuple(dims_list(fields[f"nodules.{nid}.size"].value)))
    features = _features(fields, nid)
    a = assess(nid, features, rules)
    # a level the physician confirmed reading is the reported one; a level only heard in the
    # dictation stays a suggestion that is compared with the points
    stated = fields.get(f"nodules.{nid}.physician_tirads")
    if (
        stated is not None
        and stated.status is FieldStatus.CONFIRMED
        and isinstance(stated.value, str)
        and stated.value in rules.recommendations_mm
        and not (stated.value == a.tr_level and a.tr_status is TrStatus.COMPLETE)
    ):
        return with_physician_level(a, stated.value, rules, features.locations)
    return a


def _store_override(
    overrides: dict[str, Override], path: str, value: Override, resolved: ResolvedOverrides
) -> None:
    """Store a physician value under ``path`` without losing a value kept for another nodule.

    Stored nodule paths are only storage keys: each value carries its nodule's anchor and is
    re-keyed on read. The number in ``path`` may therefore already hold a value that now
    applies to another nodule (renumbered) or to none (orphaned, still shown as a reminder);
    that value moves to a free key instead of being overwritten. Values that apply to this
    same field under an older number are replaced.

    Args:
        overrides: The report's stored values, changed in place.
        path: Current path of the field.
        value: The new value.
        resolved: Physician values as they applied before this write.
    """
    for stored in [k for k, cur in resolved.stored_to_current.items() if cur == path]:
        if stored != path:
            overrides.pop(stored, None)  # the same nodule edited earlier under another number
    held = overrides.get(path)
    parts = nodule_path_parts(path)
    if held is not None and parts is not None and resolved.stored_to_current.get(path) != path:
        taken = [p[0] for k in overrides if (p := nodule_path_parts(k)) is not None]
        spare = max([_SPARE_NODULE_KEY - 1, *taken]) + 1
        overrides[f"nodules.{spare}.{parts[1]}"] = held
    overrides[path] = value


def _parse_at(at: str) -> datetime:
    parsed = datetime.fromisoformat(at)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _str(value: FieldValue) -> str | None:
    return value if isinstance(value, str) else None


def _describe_value(path: str, value: FieldValue, lung: LungRadsSystem | None = None) -> str:
    if lung is not None:
        return lung.describe(path, value)
    spec = spec_for(path)
    if value is None:
        return AUDIT["value_unknown"]
    if spec is None:
        return str(value)
    options = OPTION_LABELS.get(spec.key, {})
    if isinstance(value, list):
        return ", ".join(options.get(v, v) for v in value)
    if isinstance(value, dict):
        return " x ".join(f"{d:g}" for d in value.values() if d is not None) + " mm"
    if isinstance(value, str):
        return options.get(value, value)
    return str(value)


def _field_title(path: str, label_of: dict[int, str], lung: LungRadsSystem | None = None) -> str:
    parts = path.split(".")
    spec = spec_for(path)
    if lung is not None:
        label = lung.label(path)
    else:
        label = PATH_LABELS.get(path) or (FIELD_LABELS.get(spec.key, path) if spec else path)
    if parts[0] == "nodules":
        return f"{label_of.get(int(parts[1]), nodule_label(int(parts[1])))} – {label}"  # noqa: RUF001
    return label


def to_contract(fields: dict[str, FieldState], ids: list[int]) -> TiradsExtraction:
    """Effective findings expressed in the tirads_extraction 1.1 contract."""

    def v(path: str) -> FieldValue:
        st = fields.get(path)
        return st.value if st else None

    def ev(path: str) -> str | None:
        st = fields.get(path)
        return (
            st.evidence.phrase
            if st and st.evidence and st.status is not FieldStatus.CONFIRMED
            else None
        )

    def dims(path: str) -> dict[str, float | None]:
        value = v(path)
        return dict(value) if isinstance(value, dict) else {}

    def item(path: str) -> dict[str, FieldValue]:
        return {"value": v(path), "evidence": ev(path)}

    def location(p: str) -> dict[str, FieldValue]:
        return {"lobe": v(p + "lobe"), "segment": v(p + "segment"), "evidence": ev(p + "lobe")}

    nodules: list[dict[str, object]] = []
    non_mass: list[dict[str, object]] = []
    for nid in ids:
        p = f"nodules.{nid}."
        size = {**dims(p + "size"), "evidence": ev(p + "size")}
        if is_non_mass(fields, nid):
            non_mass.append(
                {
                    "kind": v(p + "kind"),
                    "location": location(p),
                    "size": size,
                    "margin": item(p + "margin"),
                    "definition": item(p + "definition"),
                }
            )
            continue
        nodules.append(
            {
                "nodule_id": len(nodules) + 1,
                "location": location(p),
                "size": size,
                **{
                    k: item(p + k)
                    for k in (
                        "composition",
                        "predominant",
                        "echogenicity",
                        "shape",
                        "margin",
                        "definition",
                        "echogenic_foci",
                        "physician_tirads",
                    )
                },
                "other_description": v(p + "other_description"),
            }
        )
    return TiradsExtraction.model_validate(
        {
            "gland": {
                "right_lobe": dims("gland.right_lobe"),
                "left_lobe": dims("gland.left_lobe"),
                "isthmus_thickness_mm": v("gland.isthmus_thickness_mm"),
                "echotexture": v("gland.echotexture"),
                "vascularity": v("gland.vascularity"),
            },
            "nodules": nodules,
            "non_mass_lesions": non_mass,
            "lymph_nodes": {
                **{
                    side: {
                        "impression": v(f"lymph.{side}.status"),
                        "description": v(f"lymph.{side}.description"),
                    }
                    for side in ("right", "left")
                },
                "unsided_description": v("lymph.unsided.description"),
            },
            "other_findings": None,
            "physician_impression": v("impression"),
        }
    )


@dataclass(frozen=True)
class _Findings:
    """What the transcript and the physician's values give, before any template."""

    extraction: ExtractionResult
    slm_status: SlmStatus
    resolved: ResolvedOverrides
    fields: dict[str, FieldState]
    ids: list[int]
    assessments: dict[int, NoduleAssessment]
    # Lung-RADS reports only: the engine's assessment and the views built from it
    lung: LungResult | None = None
    lung_assessment: ExamAssessment | None = None


def _lung_dims(fields: dict[str, FieldState], nid: int) -> tuple[float, ...]:
    """Axes of a Lung-RADS nodule size, for its "not scored" TI-RADS assessment."""
    st = fields.get(f"nodules.{nid}.size")
    value = st.value if st else None
    if not isinstance(value, dict):
        return ()
    return tuple(float(v) for v in value.values() if isinstance(v, int | float) and v > 0)


def _freeze(extraction: ExtractionResult) -> FrozenExtraction:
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


def _kept(view: ReportRead) -> FinalizedView:
    """The derived part of a view, kept when a report is finalized."""
    return FinalizedView(
        fields=view.fields,
        nodules=view.nodules,
        issues=view.issues,
        checklist=view.checklist,
        report=view.report,
        extraction=view.extraction,
        rules_version=view.rules_version,
        lungrads=view.lungrads,
    )


class ReportService:
    """Case management and the derivation pipeline."""

    def __init__(
        self,
        store: ReportStore,
        rules: TiradsRules,
        builtin_templates: dict[str, ReportTemplate],
        extractor: Extractor = extract,
        clock: Callable[[], datetime] = now,
        voices: VoiceProfileService | None = None,
        slm_sole_source: bool = True,
        forms: FormRegistry | None = None,
        systems: RadsRegistry | None = None,
        allow_draft_forms: bool = False,
    ) -> None:
        """Wire the service to its store, rule set, templates, extractor and voice profiles.

        ``slm_sole_source`` (ADR 0011): the SLM answer alone fills the draft; the rules' values
        are shown only while the SLM is off or after it failed. False: the rules fill its gaps.
        ``forms``: the enabled forms (V2R_FORMS); None = TI-RADS alone.
        ``systems``: the RADS systems by form id; None = the built-in ones.
        ``allow_draft_forms``: reports of a draft pack (version ``*-draft``) may be signed; only
        outside hospital deployments (owner decision 7, 2026-12-09).
        """
        self._store = store
        self._rules = rules
        self._builtin = builtin_templates
        self._extract = extractor
        self._now = clock
        self._voices = voices
        self._sole = slm_sole_source
        self._forms = forms or builtin_forms()
        self._systems = systems or RadsRegistry(
            RadsContext(self._forms.root, rules), self._forms.ids
        )
        self._allow_draft = allow_draft_forms
        self._slm: SlmRunner | None = None
        # open dictation sessions per case; the SLM waits until the last one ends
        self._dictating: Counter[str] = Counter()

    def use_slm(self, runner: SlmRunner | None) -> None:
        """Let an SLM fill the findings after dictation, the rules its gaps (None: off)."""
        self._slm = runner

    @property
    def systems(self) -> RadsRegistry:
        """The RADS systems by form id."""
        return self._systems

    @staticmethod
    def _as_lung(system: RadsSystem | None) -> LungRadsSystem | None:
        return system if isinstance(system, LungRadsSystem) else None

    def _lung_of(self, report: StoredReport) -> LungRadsSystem | None:
        """The Lung-RADS system of a Lung-RADS report, even once it is no longer offered."""
        return self._as_lung(self._systems.get(report.form_id))

    def _registry(self, report: StoredReport) -> FieldRegistry | None:
        lung = self._lung_of(report)
        return lung.registry if lung else None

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

    def list_templates(self, form_id: str | None = None) -> list[AnyTemplate]:
        """Built-in templates first, then custom ones; only those of ``form_id`` when named.

        The Lung-RADS form's templates are its pack's (PR #92), listed after the others.
        """
        templates: list[AnyTemplate] = [*self._all_templates(), *self._lung_templates()]
        if form_id is None:
            enabled = set(self._forms.ids)
            return [t for t in templates if t.form_id in enabled]
        form = self.form(form_id)
        return [t for t in templates if t.form_id == form.id]

    def _all_templates(self) -> list[ReportTemplate]:
        """Every template, of enabled forms or not (a report keeps rendering with its own)."""
        return [*self._builtin.values(), *self._store.list_templates()]

    def _lung_templates(self) -> list[LungReportTemplate]:
        """The Lung-RADS pack's templates, when this deployment offers the form."""
        active = map(self._as_lung, self._systems.active())
        return [t for lung in active if lung for t in lung.templates.values()]

    def get_template(self, template_id: str) -> AnyTemplate:
        """One template, of any form (creating a report checks that its form is enabled)."""
        templates: list[AnyTemplate] = [*self._all_templates(), *self._lung_templates()]
        for tpl in templates:
            if tpl.id == template_id:
                return tpl
        raise TemplateNotFoundError(f"Template {template_id} not found")

    def _refuse_lung_template(self, form_id: str | None, template_id: str | None) -> None:
        """Lung-RADS templates come from the pack: none is made, changed or deleted here."""
        lung_ids = {t.id for t in self._lung_templates()}
        if form_id == LUNGRADS_FORM_ID or template_id in lung_ids:
            raise TemplateReadOnlyError("Lung-RADS templates come from the form pack")

    def save_template(self, body: TemplateWrite, template_id: str | None = None) -> ReportTemplate:
        """Create a custom template, or update one (built-ins are read-only)."""
        self._refuse_lung_template(body.form_id, template_id)
        if template_id is not None:
            if template_id in self._builtin:
                raise TemplateReadOnlyError("Built-in templates are read-only")
            self.get_template(template_id)
        tpl = ReportTemplate(
            id=template_id or f"custom-{uuid.uuid4().hex[:8]}", builtin=False, **body.model_dump()
        )
        self._store.save_template(tpl)
        return tpl

    def delete_template(self, template_id: str) -> None:
        """Remove a custom template; reports that use it keep their copy of it."""
        self._refuse_lung_template(None, template_id)
        if template_id in self._builtin:
            raise TemplateReadOnlyError("Built-in templates are read-only")
        template = self._find_template(template_id)
        if template is None:
            raise TemplateNotFoundError(f"Template {template_id} not found")
        for report in self._store.list_reports():
            if report.template_id == template_id and report.status is ReportStatus.DRAFT:
                report.state.template_snapshot = template  # its latest version
                self._store.save_report(report)
        self._store.delete_template(template_id)

    def _find_template(self, template_id: str) -> ReportTemplate | None:
        return next((t for t in self._all_templates() if t.id == template_id), None)

    def _lung_template_of(self, report: StoredReport, lung: LungRadsSystem) -> LungReportTemplate:
        """Template a Lung-RADS report is printed with; same rules as ``_template_of``."""
        snapshot = report.state.lung_template_snapshot
        if report.status is ReportStatus.FINALIZED and snapshot is not None:
            return snapshot
        current = lung.templates.get(report.template_id)
        if current is not None:
            return current
        if snapshot is not None:
            return snapshot
        raise ReportTemplateMissingError(
            f"Template {report.template_id} of report {report.id} no longer exists",
            {"report_id": report.id, "template_id": report.template_id},
        )

    def _keep_template_copy(self, report: StoredReport) -> None:
        """Copy the report's current template into it (a draft is saved, or it is signed)."""
        lung = self._lung_of(report)
        if lung is not None:
            lung_current = lung.templates.get(report.template_id)
            if lung_current is not None:
                report.state.lung_template_snapshot = lung_current
            return
        current = self._find_template(report.template_id)
        if current is not None:
            report.state.template_snapshot = current

    def _template_of(self, report: StoredReport) -> ReportTemplate:
        """Template a report is rendered with.

        A finalized report uses the copy taken when it was finalized. A draft uses the current
        template, or its last copy when the template has been deleted.
        """
        snapshot = report.state.template_snapshot
        if report.status is ReportStatus.FINALIZED and snapshot is not None:
            return snapshot
        current = self._find_template(report.template_id)
        if current is not None:
            return current
        if snapshot is not None:
            return snapshot
        raise ReportTemplateMissingError(
            f"Template {report.template_id} of report {report.id} no longer exists",
            {"report_id": report.id, "template_id": report.template_id},
        )

    def freeze_legacy_finalized_templates(self) -> int:
        """Keep reports finalized before template copies existed from changing any further.

        Their template may already have been edited since they were signed, so the copy is the
        template as it is now, not necessarily the signed version; the event says so. Reports
        whose template is gone are left as they are (see ReportTemplateMissingError). Safe to
        run on every start: reports that already have a copy are skipped.

        Returns:
            How many reports received a copy.
        """
        frozen = 0
        for report in self._store.list_reports():
            if report.status is not ReportStatus.FINALIZED or report.state.template_snapshot:
                continue
            if report.form_id == LUNGRADS_FORM_ID:
                continue  # signed with its copy from the start
            current = self._find_template(report.template_id)
            if current is None:
                continue
            report.state.template_snapshot = current
            self._store.save_report(report)
            self._store.add_event(
                report.id,
                "template_frozen",
                AUDIT["template_frozen"].format(template=current.name),
                {"template_id": current.id},
            )
            frozen += 1
        return frozen

    def freeze_legacy_finalized_extractions(self) -> int:
        """Keep reports finalized before extractions were kept from changing any further.

        Their extraction is the one today's rules produce, which may already differ from what
        was read when they were signed; the event says so. Safe to run on every start: reports
        that already have one are skipped.

        Returns:
            How many reports received a frozen extraction.
        """
        frozen = 0
        for report in self._store.list_reports():
            if report.status is not ReportStatus.FINALIZED or report.state.finalized_extraction:
                continue
            extraction, _, _ = self._derive(report)
            report.state.finalized_extraction = _freeze(extraction)
            self._store.save_report(report)
            self._store.add_event(report.id, "extraction_frozen", AUDIT["extraction_frozen"])
            frozen += 1
        return frozen

    def freeze_legacy_finalized_views(self) -> int:
        """Keep reports finalized before their view was kept from changing any further.

        Their view is the one today's rules and wording produce, which may already differ from
        what was signed; the event says so. Run after the template and extraction copies, so the
        view is built from those. Reports whose template is gone are left as they are (their
        text cannot be rebuilt). Safe to run on every start: reports that already have one are
        skipped.

        Returns:
            How many reports received a kept view.
        """
        frozen = 0
        for report in self._store.list_reports():
            if report.status is not ReportStatus.FINALIZED or report.state.finalized_view:
                continue
            try:
                report.state.finalized_view = _kept(self._build_view(report))
            except ReportTemplateMissingError:
                continue
            self._store.save_report(report)
            self._store.add_event(report.id, "view_frozen", AUDIT["view_frozen"])
            frozen += 1
        return frozen

    # -- cases -----------------------------------------------------------------
    def _load(self, report_id: str) -> StoredReport:
        report = self._store.get_report(report_id)
        if report is None:
            raise ReportNotFoundError(f"Report {report_id} not found")
        return report

    def _load_draft(self, report_id: str) -> StoredReport:
        report = self._load(report_id)
        if report.status is ReportStatus.FINALIZED:
            raise ReportFinalizedError("Report is finalized; reopen it to edit")
        return report

    def _save(
        self,
        report: StoredReport,
        kind: str,
        summary: str,
        payload: dict[str, object] | None = None,
    ) -> ReportRead:
        report.updated_at = self._now()
        if kind in _DATA_EVENTS:
            report.state.data_revision += 1
        if report.status is ReportStatus.DRAFT or kind == "finalized":
            self._keep_template_copy(report)
        switched = self._switch_to_nodule_template(report, kind)
        self._store.save_report(report)
        self._store.add_event(report.id, kind, summary, payload)
        if switched:
            self._switched_event(report)
        if kind in _TRANSCRIPT_EVENTS:
            self._request_slm(report)
        return self.view(report)

    def _switched_event(self, report: StoredReport) -> None:
        tpl = self.get_template(report.template_id)
        self._store.add_event(
            report.id, "template_switched", AUDIT["template_switched"].format(template=tpl.name)
        )

    def _switch_to_nodule_template(self, report: StoredReport, kind: str) -> bool:
        """Move a normal-template case to the nodule template once it has a nodule.

        TI-RADS: when the rules hear one in the transcript. Lung-RADS: when the case has one,
        read by the LLM or added by hand (no rule reads its transcript, ADR 0012 §2). Only for a
        first examination (no earlier completed study of the patient), and never again after
        the physician undid it or picked a template themselves.
        """
        state = report.state
        if state.template_switch_declined or state.template_switch is not None:
            return False
        lung = self._lung_of(report)
        if lung is not None:
            target = lung.nodule_template()
            current = lung.templates.get(report.template_id)
            if kind not in _DATA_EVENTS and kind != "slm_extracted":
                return False
            if target is None or current is None or current.kind is not LungTemplateKind.NORMAL:
                return False
            if not self._findings(report).ids:
                return False
            to_id = target.id
        elif report.form_id == TIRADS_FORM_ID:
            if kind not in _TRANSCRIPT_EVENTS:
                return False
            if self._template_of(report).kind is not TemplateKind.NORMAL:
                return False
            if NODULE_TEMPLATE_ID not in self._builtin:
                return False
            segments = [SegmentInput(id=s.id, text=s.text) for s in state.transcript]
            if not self._extract(segments, self._voice_rules(report)).nodule_ids:
                return False
            to_id = NODULE_TEMPLATE_ID
        else:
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
        self._request_slm(report)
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
            ids, assessments, lung = self._assessments(report)
            # a provisional level is a lower bound, shown as "≥TR4"
            levels = [
                ("≥" if a.tr_status is not TrStatus.COMPLETE else "") + a.tr_level
                for a in assessments.values()
                if a.tr_level
            ]
            rows.append(
                ReportSummary(
                    id=report.id,
                    status=report.status,
                    patient=self._patient_of(report),
                    template_id=report.template_id,
                    form_id=report.form_id,
                    form_version=report.form_version,
                    created_at=report.created_at,
                    updated_at=report.updated_at,
                    finalized_at=report.finalized_at,
                    printed_at=report.printed_at,
                    order=report.order,
                    nodule_count=len(ids),
                    highest_tr=max(levels, key=lambda t: t[-1], default=None),
                    category=lung.category if lung else None,
                    s=lung.s if lung else None,
                )
            )
        return rows

    def update(self, report_id: str, body: ReportUpdate) -> ReportRead:
        """Change template, order details or signatories."""
        report = self._load_draft(report_id)
        changes = []
        if body.template_id is not None and body.template_id != report.template_id:
            tpl = self.get_template(body.template_id)
            if tpl.form_id != report.form_id:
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
    ) -> ReportRead:
        """Append a final utterance (ASR) or a typed line, read with ``profile_id`` if given.

        ``user_id`` is the signed-in user; the profile must be theirs.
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
        )
        report.state.transcript.append(seg)
        self._use_voice(report, voice)
        who = AUDIT["source_asr"] if source is SegmentSource.ASR else AUDIT["source_typed"]
        summary = AUDIT["segment_added"].format(source=who, text=text[:80])
        return self._save(report, "segment_added", summary)

    def edit_segment(
        self,
        report_id: str,
        segment_id: str,
        text: str,
        profile_id: str | None = None,
        user_id: str | None = None,
    ) -> ReportRead:
        """Correct a transcript line; the ASR original is kept."""
        report = self._load_draft(report_id)
        voice = self._voice_ref(profile_id, user_id)
        seg = next((s for s in report.state.transcript if s.id == segment_id), None)
        if seg is None:
            raise SegmentNotFoundError(f"Segment {segment_id} not found")
        self._use_voice(report, voice)
        old = seg.text
        seg.text = text.strip()
        seg.edited = seg.text != seg.original_text
        summary = AUDIT["segment_edited"].format(old=old[:60], new=seg.text[:60])
        return self._save(report, "segment_edited", summary)

    def _voice_ref(
        self, profile_id: str | None, user_id: str | None = None
    ) -> VoiceProfileRef | None:
        """Latest version of the profile dictation continues with; unknown ids are an error."""
        if profile_id is None:
            return None
        if self._voices is None:
            raise VoiceProfileNotFoundError(f"Voice profile {profile_id} not found")
        return self._voices.current(profile_id, user_id)

    def _use_voice(self, report: StoredReport, voice: VoiceProfileRef | None) -> None:
        """Read this draft with ``voice`` from now on; the change is in the audit trail."""
        if voice is None or voice == report.state.voice_profile or self._voices is None:
            return
        report.state.voice_profile = voice
        name = self._voices.get(voice.id, voice.version).name
        summary = AUDIT["voice_profile"].format(name=name, version=voice.version)
        self._store.add_event(report.id, "voice_profile", summary, voice.model_dump())

    def _voice_rules(self, report: StoredReport) -> list[CompiledRule]:
        """Rules of the profile version this report recorded (none without one)."""
        if self._voices is None:
            return []
        return self._voices.rules_for(report.state.voice_profile)

    def delete_segment(self, report_id: str, segment_id: str) -> ReportRead:
        """Remove a transcript line."""
        report = self._load_draft(report_id)
        before = len(report.state.transcript)
        report.state.transcript = [s for s in report.state.transcript if s.id != segment_id]
        if len(report.state.transcript) == before:
            raise SegmentNotFoundError(f"Segment {segment_id} not found")
        return self._save(report, "segment_deleted", AUDIT["segment_deleted"])

    # -- physician decisions ---------------------------------------------------
    def set_override(self, report_id: str, path: str, body: OverrideWrite) -> ReportRead:
        """Store the physician's value for a field; later dictation never replaces it.

        A value on a nodule is tied to that nodule's anchor, so it stays with the nodule when
        sentences are edited or deleted and never lands on another one.
        """
        report = self._load_draft(report_id)
        value = None if body.unknown else body.value
        if not is_valid_value(path, value, self._registry(report)) or (
            value is None and not body.unknown
        ):
            raise InvalidFieldError(f"Invalid value for {path}", {"path": path})
        if path.endswith("._added") and value is True:
            # the id in the path is the client's guess; the server allocates manual ids
            return self.add_nodule(report_id)
        extraction, _, resolved = self._derive(report)
        anchor = self._anchor_for(path, extraction, resolved, body.nodule_anchor)
        view = self.view(report)
        current = view.fields.get(path)
        _store_override(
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
        lung = self._lung_of(report)
        if path.endswith("._added"):
            summary = AUDIT["nodule_added"]
        elif path.endswith("._removed"):
            nodule = label_of.get(int(path.split(".")[1]), nodule_label(0))
            summary = AUDIT["nodule_removed"].format(nodule=nodule)
        else:
            summary = AUDIT["override"].format(
                field=_field_title(path, label_of, lung), value=_describe_value(path, value, lung)
            )
            if (
                current is not None
                and current.suggestion is not None
                and current.suggestion != value
            ):
                suggested = _describe_value(path, current.suggestion, lung)
                summary += AUDIT["override_suggested"].format(value=suggested)
        return self._save(report, "override", summary, {"path": path, "value": value})

    def clear_override(
        self, report_id: str, path: str, nodule_anchor: str | None = None
    ) -> ReportRead:
        """Drop the physician value so the field follows dictation again.

        Only the value that applies to ``path`` now is dropped: a value kept under the same
        number for a nodule that has left the transcript stays (and keeps its reminder).
        """
        report = self._load_draft(report_id)
        extraction, _, resolved = self._derive(report)
        if nodule_anchor is not None:
            self._anchor_for(path, extraction, resolved, nodule_anchor)
        overrides = report.state.overrides
        for stored in [k for k, cur in resolved.stored_to_current.items() if cur == path]:
            overrides.pop(stored, None)
        return self._save(report, "override_cleared", AUDIT["override_cleared"].format(path=path))

    def add_nodule(self, report_id: str) -> ReportRead:
        """Add a nodule by hand, with an id from its own never-reused range."""
        report = self._load_draft(report_id)
        state = report.state
        manual = [
            parts[0]
            for path in state.overrides
            if (parts := nodule_path_parts(path)) is not None
            and parts[1] == "_added"
            and parts[0] < _SPARE_NODULE_KEY
        ]
        nid = max(state.next_manual_nodule_id, max(manual, default=0) + 1)
        state.next_manual_nodule_id = nid + 1
        path = f"nodules.{nid}._added"
        state.overrides[path] = Override(
            value=True, at=self._now().isoformat(), anchor=manual_anchor(nid)
        )
        return self._save(report, "override", AUDIT["nodule_added"], {"path": path, "value": True})

    def _anchor_for(
        self,
        path: str,
        extraction: ExtractionResult,
        resolved: ResolvedOverrides,
        expected: str | None = None,
    ) -> str | None:
        """Anchor of the nodule a path points at now; None for fields outside nodules.

        Args:
            path: Field path as the client sent it.
            extraction: Extraction of the current transcript.
            resolved: Physician values as they apply now.
            expected: Anchor of the nodule the client showed under this path, if it sent one.

        Raises:
            NoduleMovedError: ``expected`` is given and the path now names another nodule, or
                no nodule at all (the client's numbers are out of date).
            InvalidFieldError: No nodule has this number and the client sent no anchor.
        """
        parts = nodule_path_parts(path)
        if parts is None:
            return None
        nid = parts[0]
        anchor: str | None = None
        if nid in extraction.nodule_anchors:
            anchor = extraction.nodule_anchors[nid]
        else:
            added = resolved.effective.get(f"nodules.{nid}._added")
            if added is not None and added.value is True:
                anchor = manual_anchor(nid)
        if expected is not None and anchor != expected:
            raise NoduleMovedError(
                f"{path} no longer names the nodule shown to the client",
                {"path": path, "expected": expected, "current": anchor},
            )
        if anchor is None:
            raise InvalidFieldError(f"Nodule {nid} not found", {"path": path})
        return anchor

    def confirm(self, report_id: str, kind: ConfirmationKind) -> ReportRead:
        """Accept every pending suggestion, or every default phrase in use."""
        report = self._load_draft(report_id)
        view = self.view(report)
        ts = self._now().isoformat()
        if kind is ConfirmationKind.SUGGESTIONS:
            extraction, _, resolved = self._derive(report)
            pending = [s for s in view.fields.values() if s.status is FieldStatus.SUGGESTED]
            for st in pending:
                _store_override(
                    report.state.overrides,
                    st.path,
                    Override(
                        value=st.value,
                        at=ts,
                        suggestion=st.suggestion,
                        anchor=self._anchor_for(st.path, extraction, resolved),
                    ),
                    resolved,
                )
            summary = AUDIT["confirmed_suggestions"].format(count=len(pending))
        else:
            keys = view.report.defaults_in_use
            report.state.confirmed_defaults = sorted({*report.state.confirmed_defaults, *keys})
            # Lung-RADS templates are the pack's; ``_template_of`` only knows TI-RADS ones
            labels = (
                LUNG_DEFAULT_LABELS
                if self._lung_of(report) is not None
                else default_labels(self._template_of(report))
            )
            summary = AUDIT["confirmed_defaults"].format(
                items=", ".join(labels.get(k, k) for k in keys)
            )
        return self._save(report, "confirmed", summary)

    def set_section_edit(self, report_id: str, key: str, text: str) -> ReportRead:
        """Replace a section with the physician's own text (stops auto-update)."""
        report = self._load_draft(report_id)
        if key == "diagnosis":
            report.order.clinical_diagnosis = text.strip()
            return self._save(report, "section_edited", AUDIT["diagnosis_edited"])
        if key not in EDITABLE_SECTIONS:
            raise InvalidFieldError(f"Unknown section {key}", {"section": key})
        report.state.section_edits[key] = text
        report.state.section_edited_rev[key] = report.state.data_revision
        summary = AUDIT["section_edited"].format(section=SECTION_TITLES[key])
        return self._save(report, "section_edited", summary)

    def clear_section_edit(self, report_id: str, key: str) -> ReportRead:
        """Return a section to the generated text."""
        report = self._load_draft(report_id)
        report.state.section_edits.pop(key, None)
        report.state.section_edited_rev.pop(key, None)
        summary = AUDIT["section_restored"].format(section=SECTION_TITLES.get(key, key))
        return self._save(report, "section_restored", summary)

    # -- lifecycle -------------------------------------------------------------
    def finalize(self, report_id: str) -> ReportRead:
        """Sign the report: pending suggestions are confirmed; errors block signing."""
        report = self._load_draft(report_id)
        view = self.view(report)
        errors = [i for i in view.issues if i.severity is Severity.ERROR]
        if errors:
            raise FinalizationBlockedError(
                "Report has errors", {"issues": [i.model_dump() for i in errors]}
            )
        ts = self._now()
        extraction, _, resolved = self._derive(report)
        for st in view.fields.values():
            if st.status is FieldStatus.SUGGESTED:
                _store_override(
                    report.state.overrides,
                    st.path,
                    Override(
                        value=st.value,
                        at=ts.isoformat(),
                        suggestion=st.suggestion,
                        anchor=self._anchor_for(st.path, extraction, resolved),
                    ),
                    resolved,
                )
        report.state.confirmed_defaults = sorted(
            {*report.state.confirmed_defaults, *view.report.defaults_in_use}
        )
        report.state.finalized_extraction = _freeze(extraction)
        report.state.volumes_dictated = True
        report.status = ReportStatus.FINALIZED
        report.finalized_at = ts
        self._keep_template_copy(report)  # as _save does; the view is built from it
        report.state.finalized_view = _kept(self._build_view(report))
        warnings = sum(1 for i in view.issues if i.severity is Severity.WARNING)
        return self._save(report, "finalized", AUDIT["finalized"].format(warnings=warnings))

    def reopen(self, report_id: str) -> ReportRead:
        """Return a finalized report to draft for editing."""
        report = self._load(report_id)
        report.status = ReportStatus.DRAFT
        report.finalized_at = None
        report.state.finalized_extraction = None  # the draft is read with the current rules
        report.state.finalized_view = None
        report.printed_at = None  # the printed copy no longer matches once edited
        return self._save(report, "reopened", AUDIT["reopened"])

    def mark_printed(self, report_id: str) -> ReportRead:
        """Record that the completed report was sent to the printer."""
        report = self._load(report_id)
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
            ids, assessments, lung = self._assessments(report)
            levels = [a.tr_level for a in assessments.values() if a.tr_level]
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
                    nodule_count=len(ids),
                    highest_tr=max(levels, key=lambda t: t[-1], default=None),
                    conclusion=lines,
                    category=lung.category if lung else None,
                    s=lung.s if lung else None,
                )
            )
        return sorted(studies, key=lambda s: s.ordered_at, reverse=True)

    def events(self, report_id: str) -> list[ReportEvent]:
        """Audit trail."""
        self._load(report_id)
        return self._store.list_events(report_id)

    # -- derivation ------------------------------------------------------------
    def _patient_of(self, report: StoredReport) -> Patient:
        patient = self._store.get_patient(report.patient_id)
        if patient is None:
            raise PatientNotFoundError(f"Patient {report.patient_id} not found")
        if report.state.history is not None:
            # history answered during this examination replaces the record for this report
            patient = patient.model_copy(update={"history": report.state.history})
        return patient

    def _findings(self, report: StoredReport) -> "_Findings":
        """Findings and their assessment; the template plays no part in them."""
        extraction, slm_status, resolved = self._derive(report)
        lung = self._lung_of(report)
        if lung is not None:
            return self._lung_findings(report, lung, extraction, slm_status, resolved)
        fields, ids = merge(extraction, resolved.effective)
        assessments = {nid: _assess(fields, nid, self._rules) for nid in ids}
        return _Findings(extraction, slm_status, resolved, fields, ids, assessments)

    def _lung_findings(
        self,
        report: StoredReport,
        lung: LungRadsSystem,
        extraction: ExtractionResult,
        slm_status: SlmStatus,
        resolved: ResolvedOverrides,
    ) -> "_Findings":
        """Lung-RADS findings scored by the Lung-RADS engine; nodules get no TI-RADS level."""
        fields, ids = merge(extraction, resolved.effective, lung.registry)
        assessments = {nid: not_scored(nid, _lung_dims(fields, nid)) for nid in ids}
        patient = self._store.get_patient(report.patient_id)
        exam_date = report.order.ordered_at.date()
        exam = exam_input(fields, ids, exam_date, patient.date_of_birth if patient else None)
        assessed = assess_exam(exam, lung.rules)
        categories = {c.code: c for c in lung.ontology.categories()}
        result = lung_view(assessed, fields, ids, categories, lung.rules, exam_date)
        return _Findings(
            extraction, slm_status, resolved, fields, ids, assessments, result, assessed
        )

    def _assessments(
        self, report: StoredReport
    ) -> tuple[list[int], dict[int, NoduleAssessment], LungRadsView | None]:
        """Nodule ids, assessments and the Lung-RADS result: as signed, else computed now."""
        kept = report.state.finalized_view
        if report.status is ReportStatus.FINALIZED and kept is not None:
            ids = [n.id for n in kept.nodules]
            return ids, {n.id: n.assessment for n in kept.nodules}, kept.lungrads
        found = self._findings(report)
        return found.ids, found.assessments, found.lung.exam if found.lung else None

    def view(self, report: StoredReport) -> ReportRead:
        """The case view; a finalized report shows what was signed, a draft is rebuilt."""
        kept = report.state.finalized_view
        if report.status is not ReportStatus.FINALIZED or kept is None:
            return self._build_view(report)
        state = report.state
        _, slm_status, _ = self._derive(report)
        return ReportRead(
            id=report.id,
            status=report.status,
            patient=self._patient_of(report),
            template_id=report.template_id,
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
            fields=kept.fields,
            nodules=kept.nodules,
            issues=kept.issues,
            checklist=kept.checklist,
            report=kept.report,
            extraction=kept.extraction,
            rules_version=kept.rules_version,
            slm=slm_status,
            template_switch=state.template_switch,
            voice_profile=state.voice_profile,
            lungrads=kept.lungrads,
        )

    def _build_view(self, report: StoredReport) -> ReportRead:
        """Rebuild everything derived from the stored physician input."""
        patient = self._patient_of(report)
        lung = self._lung_of(report)
        if lung is not None:
            lung_template = self._lung_template_of(report, lung)
            return self._build_lung_view(
                report, lung, patient, lung_template, self._findings(report)
            )
        template = self._template_of(report)
        state = report.state
        found = self._findings(report)
        extraction, slm_status, resolved = found.extraction, found.slm_status, found.resolved
        fields, ids, assessments = found.fields, found.ids, found.assessments
        doc = render_report(
            ReportContext(
                template=template,
                patient=patient,
                order=report.order,
                fields=fields,
                nodule_ids=ids,
                assessments=assessments,
                section_edits=state.section_edits,
                confirmed_defaults=state.confirmed_defaults,
                computed_volumes=report.status is ReportStatus.FINALIZED
                and not state.volumes_dictated,
            )
        )
        nodules: list[NoduleView] = []
        counters = {False: 0, True: 0}
        for nid in ids:
            kind = is_non_mass(fields, nid)
            counters[kind] += 1
            nodules.append(
                NoduleView(
                    id=nid,
                    index=counters[kind],
                    assessment=assessments[nid],
                    non_mass=kind,
                    anchor=extraction.nodule_anchors.get(nid, manual_anchor(nid)),
                )
            )
        issues: list[Issue] = []
        for n in nodules:
            issues.extend(
                check_nodule(n.id, nodule_label(n.index, n.non_mass), fields, n.assessment)
            )
        proc = fields["postop.procedure"].value
        removed = (
            {"right", "left"}
            if proc == "total"
            else (
                {"right"}
                if proc == "right_lobectomy"
                else {"left"}
                if proc == "left_lobectomy"
                else set()
            )
        )
        facts = ReportFacts(
            fields=fields,
            nodule_ids=ids,
            defaults_in_use=doc.defaults_in_use,
            default_labels=default_labels(template),
            stale_sections=self._stale_sections(report),
            section_titles=SECTION_TITLES,
            clinical_diagnosis=report.order.clinical_diagnosis,
            template_name=template.name,
            template_is_normal=template.kind is TemplateKind.NORMAL,
            removed_lobes=removed,
        )
        issues.extend(check_report(facts))
        issues.extend(self._orphan_issues(state.overrides, resolved.orphaned))
        satisfied = completed_checks(
            [(n.id, nodule_label(n.index, n.non_mass), n.assessment) for n in nodules], facts
        )
        return ReportRead(
            id=report.id,
            status=report.status,
            patient=patient,
            template_id=template.id,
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
            fields=fields,
            nodules=nodules,
            issues=issues,
            checklist=[*issues, *satisfied],
            report=doc,
            extraction=to_contract(fields, ids),
            rules_version=self._rules.rules_version,
            slm=slm_status,
            template_switch=state.template_switch,
            voice_profile=state.voice_profile,
        )

    def _build_lung_view(
        self,
        report: StoredReport,
        lung: LungRadsSystem,
        patient: Patient,
        template: LungReportTemplate,
        found: "_Findings",
    ) -> ReportRead:
        """The view of a Lung-RADS report: Lung-RADS result, checks and report text."""
        state = report.state
        fields, ids, result = found.fields, found.ids, found.lung
        assert result is not None and found.lung_assessment is not None
        exam = result.exam
        # the engine's category is printed as a suggestion only once the exam is complete; S is
        # never printed from a suggestion (the physician sets incidental.significant)
        computed = exam.computed_category if exam.complete else None
        doc = render_lung_report(
            LungReportContext(
                template=template,
                order=report.order,
                fields=fields,
                nodule_ids=ids,
                wording=lung.wording,
                suggestion=LungRadsSuggestion(category=computed, s_modifier=False),
                section_edits=state.section_edits,
                confirmed_defaults=state.confirmed_defaults,
            )
        )
        nodules = [
            NoduleView(
                id=nid,
                index=index,
                assessment=found.assessments[nid],
                anchor=found.extraction.nodule_anchors.get(nid, manual_anchor(nid)),
                lungrads=result.nodules.get(nid),
            )
            for index, nid in enumerate(ids, start=1)
        ]
        labels = [(n.id, nodule_label(n.index)) for n in nodules]
        issues: list[Issue] = []
        if not self._allow_draft and report.form_version.endswith("draft"):
            issues.append(draft_form_issue(report.form_id, report.form_version))
        issues += lung_issues(found.lung_assessment, result, fields, labels, lung.ontology)
        issues += report_issues(
            fields,
            report.order.clinical_diagnosis,
            self._stale_sections(report),
            SECTION_TITLES,
            doc.defaults_in_use,
            LUNG_DEFAULT_LABELS,
        )
        issues += self._orphan_issues(state.overrides, found.resolved.orphaned, lung)
        return ReportRead(
            id=report.id,
            status=report.status,
            patient=patient,
            template_id=template.id,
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
            fields=fields,
            nodules=nodules,
            issues=issues,
            checklist=list(issues),
            report=doc,
            extraction=to_contract({}, []),  # the TI-RADS contract has nothing of a Lung exam
            rules_version=lung.rules.rules_version,
            slm=found.slm_status,
            template_switch=state.template_switch,
            voice_profile=state.voice_profile,
            lungrads=result.exam,
        )

    def _derive(
        self, report: StoredReport
    ) -> tuple[ExtractionResult, SlmStatus, ResolvedOverrides]:
        """Extraction of the current transcript and the physician values that apply to it.

        A finalized report uses the extraction kept when it was signed, so a later lexicon,
        extraction or SLM-merge change never alters it; the SLM status is still reported.
        """
        frozen = report.state.finalized_extraction
        if report.status is ReportStatus.FINALIZED and frozen is not None:
            extraction = _thaw(frozen)
            if report.form_id != TIRADS_FORM_ID:
                _, slm_status = self._with_form_slm(report)  # status only
            else:
                _, slm_status = self._with_slm(report, extraction)  # status only; merge discarded
            return (
                extraction,
                slm_status,
                resolve_overrides(report.state.overrides, extraction.nodule_anchors),
            )
        if report.form_id != TIRADS_FORM_ID:
            # read by the LLM only (ADR 0012 §2): no rule ever reads this transcript
            extraction, slm_status = self._with_form_slm(report)
            resolved = resolve_overrides(report.state.overrides, extraction.nodule_anchors)
            return extraction, slm_status, resolved
        segments = [
            SegmentInput(id=s.id, text=s.text, at=s.started_at.isoformat())
            for s in report.state.transcript
        ]
        extracted = self._extract(segments, self._voice_rules(report))
        extraction, slm_status = self._with_slm(report, extracted)
        if report.status is ReportStatus.DRAFT:
            self._bind_legacy_overrides(report, extraction)
        resolved = resolve_overrides(report.state.overrides, extraction.nodule_anchors)
        return extraction, slm_status, resolved

    def _bind_legacy_overrides(self, report: StoredReport, extraction: ExtractionResult) -> None:
        """Give anchors to nodule values saved before anchors existed, only where provable.

        Appending a segment never renumbers nodules, so a value saved after the last edit or
        deletion of a segment still points at the nodule its number names now. Otherwise the
        nodule it was meant for is unknown: the value is kept but no longer used. Nodules added
        by hand keep their id. Finalized reports are left exactly as they were signed.
        """
        overrides = report.state.overrides
        legacy = [
            (path, parts, ov)
            for path, ov in overrides.items()
            if ov.anchor is None and (parts := nodule_path_parts(path)) is not None
        ]
        if not legacy:
            return
        changes = [
            e.at for e in self._store.list_events(report.id) if e.kind in _RENUMBERING_EVENTS
        ]
        anchors = extraction.nodule_anchors
        for path, (nid, _key), ov in legacy:
            manual = overrides.get(f"nodules.{nid}._added")
            if nid not in anchors and manual is not None and manual.value is True:
                anchor = manual_anchor(nid)
            # equal times count as "after": the clock is coarse (about 15 ms on Windows), so a
            # deletion logged right after the value can carry the same timestamp
            elif nid in anchors and not any(at >= _parse_at(ov.at) for at in changes):
                anchor = anchors[nid]
            else:
                anchor = _UNVERIFIED_ANCHOR
            overrides[path] = ov.model_copy(update={"anchor": anchor})

    @staticmethod
    def _orphan_issues(
        overrides: dict[str, Override], orphaned: list[str], lung: LungRadsSystem | None = None
    ) -> list[Issue]:
        """One non-blocking reminder per physician value whose nodule left the transcript."""
        out = []
        for path in orphaned:
            parts = nodule_path_parts(path)
            if parts is None or parts[1].startswith("_"):
                continue  # an added / removed flag means nothing without its nodule
            spec = spec_for(path)
            if lung is not None:
                feature = lung.label(path)
            else:
                feature = FIELD_LABELS.get(spec.key, parts[1]) if spec else parts[1]
            value = _describe_value(path, overrides[path].value, lung)
            out.append(orphaned_override_issue(path, feature, value))
        return out

    # -- SLM ---------------------------------------------------------------------
    def begin_dictation(self, report_id: str) -> None:
        """A dictation session opened on the case: hold the SLM until it ends."""
        self._dictating[report_id] += 1
        if self._slm is not None:
            self._slm.discard(report_id)

    def end_dictation(self, report_id: str) -> None:
        """A dictation session closed: once none is left, read the whole dictation now."""
        self._dictating[report_id] -= 1
        if self._dictating[report_id] > 0:
            return
        del self._dictating[report_id]
        report = self._store.get_report(report_id)
        if report is not None:
            self._request_slm(report, delay_s=0.0)

    def _request_slm(self, report: StoredReport, delay_s: float | None = None) -> None:
        """Queue an SLM run when this draft's transcript has no answer yet.

        Never while the case is being dictated: the SLM reads the dictation once, at its end.
        """
        if self._slm is None or report.status is not ReportStatus.DRAFT:
            return
        if self._dictating[report.id] > 0 or self._slm.request_for(report.form_id) is None:
            return
        lines = [s.text for s in report.state.transcript]
        digest = transcript_hash(lines)
        record = report.state.slm
        if digest is None or (record is not None and record.transcript_hash == digest):
            return
        if self._slm.state_of(report.id, digest) is None:
            self._slm.submit(report.id, digest, slm_input(lines), delay_s, report.form_id)

    def store_slm_result(self, report_id: str, record: SlmRecord) -> None:
        """Keep an SLM answer with its case, unless the transcript changed while it ran.

        An answer that arrives after the case was signed is not used (a finalized report never
        changes), but the case history says so: the physician signed without the AI's reading.
        """
        report = self._store.get_report(report_id)
        if report is None:
            return
        current = (
            transcript_hash([s.text for s in report.state.transcript]) == record.transcript_hash
        )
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
        switched = self._switch_to_nodule_template(report, "slm_extracted")
        self._store.save_report(report)
        self._store.add_event(
            report.id,
            "slm_extracted",
            AUDIT["slm_extracted"].format(model=record.model, result=result),
            {"request_version": record.request_version, "error": record.error_message},
        )
        if switched:
            self._switched_event(report)

    def _with_slm(
        self, report: StoredReport, rules: ExtractionResult
    ) -> tuple[ExtractionResult, SlmStatus]:
        """Rule suggestions plus the stored SLM answer for this exact transcript.

        As sole source, a draft waiting for a new SLM answer keeps showing the last one (the
        nodules stay where they are while the physician re-reads a part), or no values before
        the first; the rules never mix in.
        """
        transcript = report.state.transcript
        digest = transcript_hash([s.text for s in transcript])
        record = report.state.slm
        runner = self._slm
        request = runner.request_for(report.form_id) if runner else None
        status = SlmStatus(
            state=SlmState.OFF,
            model=runner.model if runner else None,
            request_version=request.version if request else None,
        )
        if digest is None:
            status.state = SlmState.IDLE if runner else SlmState.OFF
            return rules, status
        live = runner.state_of(report.id, digest) if runner else None
        if record is None or record.transcript_hash != digest:
            if live is not None:
                status.state = live
            elif runner is not None and report.status is ReportStatus.DRAFT:
                status.state = SlmState.QUEUED
            return self._waiting(rules, status, record, transcript), status
        status.model = record.model
        status.request_version = record.request_version
        status.finished_at = record.finished_at
        status.duration_s = record.duration_s
        if record.extraction is None:
            status.state = SlmState.ERROR
            status.error_code = record.error_code
            return rules, status
        merged, filled = self._merged(rules, record, transcript)
        status.state = SlmState.READY
        status.filled = filled
        return merged, status

    def _merged(
        self, rules: ExtractionResult, record: SlmRecord, transcript: list[TranscriptSegment]
    ) -> tuple[ExtractionResult, int]:
        """The rules and an SLM answer (with sizes in the dictated order) merged."""
        assert record.extraction is not None
        last = transcript[-1]
        answer = in_dictated_order(record.extraction, [with_digits(s.text) for s in transcript])
        return merge_slm(
            rules,
            answer,
            SlmSource(model=record.model, segment_id=last.id, at=last.started_at.isoformat()),
            sole=self._sole,
        )

    def _with_form_slm(self, report: StoredReport) -> tuple[ExtractionResult, SlmStatus]:
        """The LLM's reading of a report of a form read by the LLM only (no rules at all).

        Only an answer for this exact transcript is used. Without one (LLM off, failed, still
        running, or the transcript changed since) the draft has no LLM values: the physician
        fills the fields by hand, and the physician's own values are kept either way.
        """
        empty = ExtractionResult(suggestions={}, nodule_ids=[], nodule_evidence={})
        transcript = report.state.transcript
        digest = transcript_hash([s.text for s in transcript])
        record = report.state.slm
        runner = self._slm
        request = runner.request_for(report.form_id) if runner else None
        status = SlmStatus(
            state=SlmState.OFF,
            model=runner.model if runner and request else None,
            request_version=request.version if request else None,
        )
        lung = self._lung_of(report)
        if digest is None:
            status.state = SlmState.IDLE if request else SlmState.OFF
            return empty, status
        if record is None or record.transcript_hash != digest:
            live = runner.state_of(report.id, digest) if runner and request else None
            if live is not None:
                status.state = live
            elif request is not None and report.status is ReportStatus.DRAFT:
                status.state = SlmState.QUEUED
            return empty, status
        status.model = record.model
        status.request_version = record.request_version
        status.finished_at = record.finished_at
        status.duration_s = record.duration_s
        if record.lungrads_extraction is None or lung is None:
            status.state = SlmState.ERROR
            status.error_code = record.error_code
            return empty, status
        segments = [
            AnswerSegment(id=s.id, text=s.text, at=s.started_at.isoformat()) for s in transcript
        ]
        result = lung_extraction_result(
            record.lungrads_extraction, segments, lung.registry, lung.label, record.model, digest
        )
        status.state = SlmState.READY
        status.filled = len(result.suggestions)
        return result, status

    def _waiting(
        self,
        rules: ExtractionResult,
        status: SlmStatus,
        record: SlmRecord | None,
        transcript: list[TranscriptSegment],
    ) -> ExtractionResult:
        """What a draft shows while its SLM answer is queued or running."""
        if not self._sole or status.state not in (SlmState.QUEUED, SlmState.RUNNING):
            return rules
        if record is not None and record.extraction is not None:
            return self._merged(rules, record, transcript)[0]
        return replace(rules, suggestions={})

    @staticmethod
    def _stale_sections(report: StoredReport) -> list[str]:
        state = report.state
        return [
            k
            for k, rev in state.section_edited_rev.items()
            if k in state.section_edits and state.data_revision > rev
        ]
