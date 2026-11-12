"""Interfaces implemented by adapters."""

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from app.domain.dictation.extraction import ExtractionResult, SegmentInput
from app.schemas.reports import Patient, PatientCreate, ReportEvent, StoredReport
from app.schemas.templates import ReportTemplate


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

    async def transcribe(self, audio: bytes, sample_rate_hz: int, context: str = "") -> str:
        """Return the transcript of the given audio.

        ``context`` is the final text dictated just before this audio; an engine may use it
        to keep spelling and vocabulary consistent (PhoWhisper's prompt) or ignore it.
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

    def __call__(self, segments: Sequence[SegmentInput]) -> ExtractionResult:
        """Return suggestions with evidence for the final transcript."""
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

    def save_report(self, report: StoredReport) -> None:
        """Insert or replace a case."""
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

    def save_template(self, template: ReportTemplate) -> None:
        """Insert or replace a custom template."""
        ...

    def list_templates(self) -> list[ReportTemplate]:
        """Custom templates."""
        ...

    def delete_template(self, template_id: str) -> None:
        """Remove a custom template."""
        ...
