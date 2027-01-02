"""Patients, report cases and their API request/response models."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.common.formatting import plain_text
from app.domain.lungrads.template import LungReportTemplate
from app.schemas.assessment import Issue, NoduleAssessment, ReportDocument
from app.schemas.extraction import TiradsExtraction
from app.schemas.findings import Evidence, FieldState, FieldValue, Override, Suggestion
from app.schemas.formatting import MAX_LINES, MAX_TEXT, FormattedLine
from app.schemas.forms import TIRADS_FORM_ID, TIRADS_FORM_VERSION
from app.schemas.lungrads import LungExtraction, LungRadsView, NoduleLungRads
from app.schemas.rads_result import ExamResult, LesionResult
from app.schemas.templates import ReportTemplate
from app.schemas.voice_profiles import VoiceProfileRef


class Gender(StrEnum):
    """Patient gender as printed on the report."""

    MALE = "male"
    FEMALE = "female"


class ReportStatus(StrEnum):
    """Report lifecycle."""

    DRAFT = "draft"
    FINALIZED = "finalized"


class SegmentSource(StrEnum):
    """Where a transcript segment came from."""

    ASR = "asr"
    TYPED = "typed"
    SEED = "seed"


class PatientHistory(BaseModel):
    """History items printed at the top of the description; None = not recorded."""

    personal_thyroid_cancer: bool | None = None
    family_thyroid_cancer: bool | None = None
    radiation_exposure: bool | None = None
    thyroid_diseases: list[str] | None = None


MAX_PID = 999_999_999_999  # 12 digits; hospital PIDs are positive integers


class Patient(BaseModel):
    """Patient record from the patient directory (ADR 0008)."""

    id: str
    pid: int = Field(gt=0, le=MAX_PID)
    full_name: str
    gender: Gender
    date_of_birth: date
    history: PatientHistory = PatientHistory()


class PatientLookup(BaseModel):
    """PID typed by the physician; sent in the body so it stays out of URLs and access logs."""

    pid: int = Field(gt=0, le=MAX_PID)


class PatientCreate(BaseModel):
    """New patient for the local directory; HIS-backed deployments never register patients."""

    pid: int = Field(gt=0, le=MAX_PID)
    full_name: str = Field(min_length=2, max_length=120)
    gender: Gender
    date_of_birth: date

    @model_validator(mode="after")
    def _check(self) -> "PatientCreate":
        self.full_name = " ".join(self.full_name.split())
        if len(self.full_name) < 2:
            raise ValueError("full_name is required")
        if not date(1900, 1, 1) <= self.date_of_birth <= date.today():
            raise ValueError("date_of_birth must be between 1900-01-01 and today")
        return self


class PatientDirectoryInfo(BaseModel):
    """Where patient records come from and what the UI may do with them."""

    source: str
    # local directory only: offer the PIDs as suggestions and allow registering patients
    can_list: bool
    can_register: bool


class Order(BaseModel):
    """Imaging order details printed in the report header."""

    ordered_at: datetime
    exam_type: str = "Ngoại trú"
    service: str = "Siêu âm"
    order_name: str = "Siêu âm tuyến giáp"
    rpid: str = ""
    clinical_diagnosis: str = ""


class TranscriptSegment(BaseModel):
    """One final utterance. ``original_text`` keeps what ASR produced before edits."""

    id: str
    text: str
    original_text: str
    source: SegmentSource
    engine: str | None = None
    started_at: datetime
    ended_at: datetime | None = None
    edited: bool = False
    # which dictation the line comes from and where its audio ends there (bytes), so that a
    # dictation goes on after a lost connection or a restart without storing a line twice
    dictation: str | None = Field(default=None, exclude_if=lambda v: v is None)
    audio_end: int | None = Field(default=None, exclude_if=lambda v: v is None)


class SlmRecord(BaseModel):
    """Last SLM answer for a transcript, stored with the case so a printed report never changes."""

    transcript_hash: str
    model: str
    request_version: str
    extraction: TiradsExtraction | None = None
    # the answer for a Lung-RADS report (ADR 0013); absent from TI-RADS records
    lungrads_extraction: LungExtraction | None = Field(default=None, exclude_if=lambda v: v is None)
    # the answer for a report of any later system, as JSON of that system's own answer model
    answer: dict[str, Any] | None = Field(default=None, exclude_if=lambda v: v is None)
    error_code: str | None = None
    error_message: str | None = None
    finished_at: datetime
    duration_s: float

    @model_validator(mode="before")
    @classmethod
    def _upgrade_stored_extraction(cls, data: Any) -> Any:
        """Read answers stored under extraction schemas 1.1 and 1.2.

        Schema 1.2 dropped ``gland.isthmus_thickness`` (department convention: the isthmus is
        given in mm only), so a 1.1 answer drops that one key. Schema 1.3 only added fields
        (volumes, relation, comparison, post-op; ADR 0011), which an older answer leaves null.
        """
        if not isinstance(data, dict) or not isinstance(data.get("extraction"), dict):
            return data
        extraction = data["extraction"]
        version = extraction.get("schema_version")
        if version == "1.1":
            gland = {
                k: v for k, v in (extraction.get("gland") or {}).items() if k != "isthmus_thickness"
            }
            extraction = {**extraction, "gland": gland}
        elif version != "1.2":
            return data
        return {**data, "extraction": {**extraction, "schema_version": "1.3"}}


class TemplateSwitch(BaseModel):
    """The app moved the case from a normal template to the nodule one when a nodule was heard."""

    from_template_id: str
    to_template_id: str
    at: datetime


class FrozenExtraction(BaseModel):
    """The extraction a report was signed with: suggestions, nodules and their identities."""

    suggestions: dict[str, Suggestion] = {}
    nodule_ids: list[int] = []
    nodule_evidence: dict[int, Evidence] = {}
    nodule_anchors: dict[int, str] = {}


class NoduleView(BaseModel):
    """Nodule identity plus rule-engine result."""

    id: int
    index: int  # counted separately for nodules and non-mass lesions
    assessment: NoduleAssessment
    non_mass: bool = False
    # identity that survives renumbering; send it back as ``OverrideWrite.nodule_anchor``
    anchor: str | None = None
    # Lung-RADS reports only; absent (not null) on TI-RADS nodules, so their output is unchanged
    lungrads: NoduleLungRads | None = Field(default=None, exclude_if=lambda v: v is None)
    # the same for any later system
    result: LesionResult | None = Field(default=None, exclude_if=lambda v: v is None)


class FinalizedView(BaseModel):
    """The derived part of a report as it was signed (see ``ReportState.finalized_view``)."""

    fields: dict[str, FieldState]
    nodules: list[NoduleView]
    issues: list[Issue]
    checklist: list[Issue]
    report: ReportDocument
    extraction: TiradsExtraction
    rules_version: str
    # Lung-RADS reports only (absent on TI-RADS ones)
    lungrads: LungRadsView | None = Field(default=None, exclude_if=lambda v: v is None)
    # the exam result of any later system
    result: ExamResult | None = Field(default=None, exclude_if=lambda v: v is None)


class ReportState(BaseModel):
    """Everything the physician produced for one case; derived data is recomputed."""

    transcript: list[TranscriptSegment] = []
    overrides: dict[str, Override] = {}
    section_edits: dict[str, str] = {}
    # formatting of a hand-edited section whose text alone is in section_edits (ADR 0016)
    section_formats: dict[str, list[FormattedLine]] = Field(
        default_factory=dict, exclude_if=lambda v: not v
    )
    # data_revision counts changes to transcript and findings; a hand-edited section is stale
    # once the revision moves past the one it was edited at
    data_revision: int = 0
    section_edited_rev: dict[str, int] = {}
    confirmed_defaults: list[str] = []
    doctor_name: str = ""
    typist_name: str = ""
    slm: SlmRecord | None = None
    # history answers given for this examination; None = use the patient record as it is
    history: PatientHistory | None = None
    # the automatic switch to the nodule template; cleared when the physician picks a template
    template_switch: TemplateSwitch | None = None
    # the physician undid the switch, so the case keeps its template from then on
    template_switch_declined: bool = False
    # ids for nodules the physician adds by hand: a separate range from dictated nodules
    # (numbered 1, 2, ... in dictation order) and never reused, even after a removal
    next_manual_nodule_id: int = 1000
    # the template as it was when the report was last saved as a draft or finalized: a
    # finalized report is rendered from it, so later edits or deletion of the template never
    # change what was signed; a draft follows the current template and falls back to this
    # copy only if the template was deleted. None = saved before this field existed.
    template_snapshot: ReportTemplate | None = None
    # the same copy for a Lung-RADS report, whose templates are the pack's (PR #92); a
    # Lung-RADS report never has a template_snapshot
    lung_template_snapshot: LungReportTemplate | None = None
    # the voice profile version the transcript is read with; a draft moves to the profile's
    # latest version when dictation continues with it, a finalized report keeps this one
    voice_profile: VoiceProfileRef | None = None
    # the extraction as it was when the report was finalized (rules and SLM merged): a
    # finalized report is rebuilt from it, so later changes to the lexicon, the extraction code
    # or the SLM merge never change what was signed. Cleared on reopening. None = a draft, or a
    # report finalized before this field existed.
    finalized_extraction: FrozenExtraction | None = None
    # signed with dictated volumes; a report finalized before (False) keeps printing the volume
    # the app computed from the sizes, as it was signed
    volumes_dictated: bool = False
    # signed with the impression printed after a lymph node's description; a report finalized
    # before (False, the key is absent) keeps the description alone, as it was signed
    lymph_impression_printed: bool = Field(default=False, exclude_if=lambda v: not v)
    # what the physician read when signing: findings, assessments (points, levels,
    # recommendations), checks, the rendered report and the rules version. A finalized report is
    # shown from it, so a later change of TI-RADS points, thresholds, recommendations or report
    # wording never changes what was signed. Cleared on reopening. None = a draft, or a report
    # finalized before this field existed (given a copy once at start).
    finalized_view: FinalizedView | None = None


class StoredReport(BaseModel):
    """Persisted case row."""

    id: str
    patient_id: str
    template_id: str
    # the form and its version the report was made with (rows saved before then: TI-RADS 1.0)
    form_id: str = TIRADS_FORM_ID
    form_version: str = TIRADS_FORM_VERSION
    status: ReportStatus = ReportStatus.DRAFT
    created_at: datetime
    updated_at: datetime
    finalized_at: datetime | None = None
    printed_at: datetime | None = None
    order: Order
    state: ReportState = ReportState()
    # counts the saves of the case: the store refuses a save made on an older copy, and the
    # client names the version it has read when it signs. 0 = never saved, or saved before then.
    version: int = Field(default=0, exclude_if=lambda v: v == 0)


class ReportCreate(BaseModel):
    """Open a new case for a patient."""

    patient_id: str
    template_id: str = "nodule"
    form_id: str | None = None  # an enabled form (V2R_FORMS); None = the default one
    order: Order | None = None


class ReportUpdate(BaseModel):
    """Editable case metadata."""

    template_id: str | None = None
    order: Order | None = None
    doctor_name: str | None = None
    typist_name: str | None = None
    history: PatientHistory | None = None


class NewEvent(BaseModel):
    """An audit entry to be stored together with the change it describes."""

    kind: str
    summary: str
    payload: dict[str, Any] | None = None


class SegmentCreate(BaseModel):
    """Typed transcript line."""

    text: str = Field(min_length=1, max_length=2000)
    # voice profile to read the transcript with (None = keep the report's current one)
    profile_id: str | None = None


class SegmentUpdate(BaseModel):
    """Corrected transcript line."""

    text: str = Field(max_length=2000)
    profile_id: str | None = None


class OverrideWrite(BaseModel):
    """Physician value for one field; null with ``unknown`` marks it not determinable."""

    value: FieldValue = None
    unknown: bool = False
    # anchor of the nodule the client showed under this path (``NoduleView.anchor``); when it
    # no longer matches, the write is refused (409 NODULE_MOVED) instead of landing elsewhere
    nodule_anchor: str | None = None


class SectionEditWrite(BaseModel):
    """Free-text replacement of a report section."""

    text: str = Field(max_length=MAX_TEXT)
    # the same section with its formatting; when given, the text is taken from it
    lines: list[FormattedLine] | None = Field(default=None, max_length=MAX_LINES)

    @model_validator(mode="after")
    def _text_of_lines(self) -> "SectionEditWrite":
        if self.lines is not None:
            self.text = plain_text(self.lines)
            if len(self.text) > MAX_TEXT:
                raise ValueError(f"the section is longer than {MAX_TEXT} characters")
        return self


class ConfirmationKind(StrEnum):
    """What a one-click confirmation accepts."""

    SUGGESTIONS = "suggestions"
    DEFAULTS = "defaults"


class ConfirmationCreate(BaseModel):
    """Accept all pending suggestions or default phrases."""

    kind: ConfirmationKind


class ReportEvent(BaseModel):
    """Audit trail entry."""

    id: int
    at: datetime
    kind: str
    summary: str


class ReportSummary(BaseModel):
    """Row of the case list."""

    id: str
    status: ReportStatus
    patient: Patient
    template_id: str
    form_id: str
    form_version: str
    created_at: datetime
    updated_at: datetime
    finalized_at: datetime | None
    printed_at: datetime | None
    order: Order
    nodule_count: int
    highest_tr: str | None
    # Lung-RADS printed category (without S) and S; null on TI-RADS rows
    category: str | None = None
    s: bool | None = None


class PatientStudy(BaseModel):
    """A previous ultrasound of the same patient, for the history panel."""

    id: str
    status: ReportStatus
    ordered_at: datetime
    finalized_at: datetime | None
    printed_at: datetime | None
    order_name: str
    template_name: str
    form_id: str  # which system `category` belongs to
    nodule_count: int
    highest_tr: str | None
    conclusion: list[str]
    category: str | None = None  # Lung-RADS only, as in ReportSummary
    s: bool | None = None


class SlmState(StrEnum):
    """Where the SLM is for the current transcript."""

    OFF = "off"  # no SLM configured; findings come from the rules only
    IDLE = "idle"  # nothing to read yet (empty transcript)
    QUEUED = "queued"  # waiting for dictation to end, or for its turn
    RUNNING = "running"
    READY = "ready"  # its answer is merged into the findings
    ERROR = "error"


class SlmStatus(BaseModel):
    """SLM state shown above the findings panel."""

    state: SlmState = SlmState.OFF
    model: str | None = None
    request_version: str | None = None
    filled: int = 0  # findings the SLM set (the rules fill the rest)
    error_code: str | None = None
    finished_at: datetime | None = None
    duration_s: float | None = None


class ReportRead(BaseModel):
    """Full case view: stored state plus everything derived from it."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    id: str
    version: int  # sent back in If-Match, so a change is made on what was read
    status: ReportStatus
    patient: Patient
    template_id: str
    form_id: str
    form_version: str
    created_at: datetime
    updated_at: datetime
    finalized_at: datetime | None
    printed_at: datetime | None
    order: Order
    doctor_name: str
    typist_name: str
    transcript: list[TranscriptSegment]
    fields: dict[str, FieldState]
    nodules: list[NoduleView]
    issues: list[Issue]
    checklist: list[Issue]
    report: ReportDocument
    extraction: TiradsExtraction
    rules_version: str
    slm: SlmStatus = SlmStatus()
    template_switch: TemplateSwitch | None = None
    voice_profile: VoiceProfileRef | None = None
    # Lung-RADS result of the exam; null on TI-RADS reports
    lungrads: LungRadsView | None = None
    # the same for any later system; absent (not null) on TI-RADS and Lung-RADS reports
    result: ExamResult | None = Field(default=None, exclude_if=lambda v: v is None)
