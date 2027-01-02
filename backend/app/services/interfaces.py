"""Interfaces implemented by adapters."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Protocol

from app.domain.common.extraction_result import ExtractionResult, SegmentInput
from app.domain.tirads.dictation.lexicon import CompiledRule
from app.schemas.auth import ConsentNotice, ConsentRecordRead, ConsentStatus, StoredUser
from app.schemas.reports import NewEvent, Patient, PatientCreate, ReportEvent, StoredReport
from app.schemas.templates import AnyTemplate
from app.schemas.voice_profiles import VoiceProfileRead, VoiceProfileVersion


class PatientDirectory(Protocol):
    """Where patient records come from: this app's database now, the hospital system later.

    The physician only types a PID; name, gender and date of birth come from here (ADR 0008).
    """

    source: str
    can_list: bool
    can_register: bool

    def find_by_pid(self, pid: int) -> Patient | None:
        """The patient with this PID, or None."""
        ...

    def list_patients(self) -> list[Patient]:
        """Every patient, for PID suggestions; only when can_list."""
        ...

    def register(self, body: PatientCreate) -> Patient:
        """Add a patient; only when can_register."""
        ...


class AsrEngine(Protocol):
    """Speech-to-text engine."""

    async def transcribe(
        self,
        audio: bytes,
        sample_rate_hz: int,
        context: str = "",
        terms: Sequence[str] | None = None,
    ) -> str:
        """Return the transcript of the given audio.

        ``context`` is the final text dictated just before this audio; an engine may use it
        to keep spelling and vocabulary consistent (PhoWhisper's prompt) or ignore it.
        ``terms`` are words to expect, those of the form dictated; None: the engine's own list.
        """
        ...


class LocalAsrEngine(AsrEngine, Protocol):
    """ASR engine whose model is loaded into this process (one at a time)."""

    name: str

    def load(self) -> None:
        """Load the model; may take seconds and raise if files or devices are missing."""
        ...

    def unload(self) -> None:
        """Release the model and its device memory."""
        ...


class SlmClient(Protocol):
    """Structured-output SLM client (Ollama in production, a fake in tests)."""

    model: str

    async def complete_json(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: Mapping[str, Any],
        options: Mapping[str, int | float],
    ) -> str:
        """Return the raw JSON text the model produced under the given schema.

        Raises:
            SlmUnavailableError: The server cannot be reached.
            SlmModelMissingError: The model is not pulled on the server.
            SlmTimeoutError: The model did not answer in time.
        """
        ...

    async def aclose(self) -> None:
        """Release the HTTP connection pool."""
        ...


class Extractor(Protocol):
    """Transcript-to-findings extractor (rule-based today, SLM later)."""

    def __call__(
        self, segments: Sequence[SegmentInput], extra_rules: Sequence[CompiledRule] = ()
    ) -> ExtractionResult:
        """Return suggestions with evidence for the final transcript.

        ``extra_rules`` are the rules of the physician's voice profile, if any.
        """
        ...


class VoiceProfileStore(Protocol):
    """Persistence for voice profiles; versions are inserted, never updated."""

    def create_voice_profile(
        self, profile_id: str, name: str, at: datetime, user_id: str | None = None
    ) -> None:
        """Insert a profile with an empty version 1, owned by ``user_id``."""
        ...

    def add_voice_profile_version(
        self, profile_id: str, version: int, body: VoiceProfileVersion, at: datetime
    ) -> bool:
        """Insert a version; False when that version number already exists."""
        ...

    def get_voice_profile(
        self, profile_id: str, version: int | None = None
    ) -> VoiceProfileRead | None:
        """A profile at a version (the latest when None), or None."""
        ...

    def list_voice_profiles(self, user_id: str | None = None) -> list[VoiceProfileRead]:
        """Profiles at their latest version; only those of ``user_id`` when given."""
        ...


class ReportStore(Protocol):
    """Persistence for patients, cases, audit trail and custom templates."""

    def save_patient(self, patient: Patient) -> None:
        """Insert or replace a patient."""
        ...

    def list_patients(self) -> list[Patient]:
        """All patients."""
        ...

    def get_patient(self, patient_id: str) -> Patient | None:
        """One patient or None."""
        ...

    def get_patient_by_pid(self, pid: int) -> Patient | None:
        """The patient with this hospital PID, or None."""
        ...

    def log_patient_access(self, action: str, patient_id: str | None) -> None:
        """Record a lookup or registration of a patient record."""
        ...

    def save_report(self, report: StoredReport, events: Sequence[NewEvent] = ()) -> None:
        """Insert a case or replace it, with the audit entries of the change, or neither.

        Moves ``report.version`` on by one.

        Raises:
            ReportChangedError: The case was saved since ``report`` was read.
        """
        ...

    def get_report(self, report_id: str) -> StoredReport | None:
        """One case or None."""
        ...

    def list_reports(self) -> list[StoredReport]:
        """All cases."""
        ...

    def count_reports(self) -> int:
        """Number of cases."""
        ...

    def add_event(
        self, report_id: str, kind: str, summary: str, payload: dict[str, object] | None = None
    ) -> None:
        """Append an audit entry."""
        ...

    def list_events(self, report_id: str) -> list[ReportEvent]:
        """Audit trail of a case."""
        ...

    def save_template(self, template: AnyTemplate) -> None:
        """Insert or replace a custom template."""
        ...

    def list_templates(self) -> list[AnyTemplate]:
        """Custom templates."""
        ...

    def delete_template(self, template_id: str) -> None:
        """Remove a custom template."""
        ...


class AuthStore(Protocol):
    """Persistence for accounts, sign-in sessions and the append-only consent record."""

    def create_user(self, user: StoredUser) -> None:
        """Insert an account; raise UsernameTakenError when the username is in use."""
        ...

    def get_user_by_username(self, username: str) -> StoredUser | None:
        """The account with this username, or None."""
        ...

    def create_session(self, token_hash: str, user_id: str, expires_at: datetime) -> None:
        """Store a sign-in session by the hash of its token."""
        ...

    def get_session_user(self, token_hash: str) -> StoredUser | None:
        """The account of an unexpired session, or None."""
        ...

    def delete_session(self, token_hash: str) -> None:
        """End one session."""
        ...

    def delete_expired_sessions(self) -> None:
        """Remove sessions past their expiry."""
        ...

    def add_consent_records(
        self,
        user_id: str,
        notice: ConsentNotice,
        decisions: Mapping[str, ConsentStatus],
        evidence: Mapping[str, Any],
    ) -> None:
        """Append one decision per purpose, with the notice it was made on."""
        ...

    def list_consent_records(self, user_id: str) -> list[ConsentRecordRead]:
        """Consent decisions of one user, newest first."""
        ...
