"""When the LLM reads a case, and which stored answer applies to its transcript."""

from collections import Counter

from app.schemas.reports import ReportStatus, SlmState, SlmStatus, StoredReport
from app.services.rads.base import AnswerSlot, LlmAnswer
from app.services.slm import SlmRunner, transcript_hash


def transcript_digest(report: StoredReport) -> str | None:
    """Identity of the report's transcript; None when there is nothing to read."""
    return transcript_hash([s.text for s in report.state.transcript])


class SlmAnswers:
    """The LLM as the case service uses it; ``runner`` is None while it is off."""

    def __init__(self) -> None:
        """Start with the LLM off."""
        self.runner: SlmRunner | None = None
        # open dictation sessions per case; the LLM waits until the last one ends
        self._dictating: Counter[str] = Counter()

    def begin_dictation(self, report_id: str) -> None:
        """A dictation session opened on the case: hold the LLM until it ends."""
        self._dictating[report_id] += 1
        if self.runner is not None:
            self.runner.discard(report_id)

    def end_dictation(self, report_id: str) -> bool:
        """A dictation session closed; True once none is left on the case."""
        self._dictating[report_id] -= 1
        if self._dictating[report_id] > 0:
            return False
        del self._dictating[report_id]
        return True

    def request(self, report: StoredReport, delay_s: float | None = None) -> None:
        """Queue a run when this draft's transcript has no answer yet.

        Never while the case is being dictated: the LLM reads the dictation once, at its end.
        """
        if self.runner is None or report.status is not ReportStatus.DRAFT:
            return
        if self._dictating[report.id] > 0 or self.runner.request_for(report.form_id) is None:
            return
        digest = transcript_digest(report)
        record = report.state.slm
        if digest is None or (record is not None and record.transcript_hash == digest):
            return
        if self.runner.state_of(report.id, digest) is None:
            lines = [s.text for s in report.state.transcript]
            text = self.runner.input_for(report.form_id, lines)
            self.runner.submit(report.id, digest, text, delay_s, report.form_id)

    def answer_for(
        self, report: StoredReport, slot: AnswerSlot
    ) -> tuple[SlmStatus, LlmAnswer | None]:
        """Where the LLM is for the current transcript, and the answer a draft may show.

        While a new answer is on its way (``is_waiting``) that is the last one, for an earlier
        transcript; otherwise only an answer for this exact transcript.
        """
        digest, record, runner = transcript_digest(report), report.state.slm, self.runner
        request = runner.request_for(report.form_id) if runner else None
        status = SlmStatus(
            state=SlmState.OFF,
            model=runner.model if runner and request else None,
            request_version=request.version if request else None,
        )
        if digest is None:
            status.state = SlmState.IDLE if request else SlmState.OFF
            return status, None
        content = slot.read(record) if record else None
        answer = LlmAnswer(content, record.model) if record and content else None
        if record is None or record.transcript_hash != digest:
            live = runner.state_of(report.id, digest) if runner and request else None
            if live is not None:
                status.state = live
            elif request is not None and report.status is ReportStatus.DRAFT:
                status.state = SlmState.QUEUED
            return status, answer if is_waiting(status) else None
        status.model = record.model
        status.request_version = record.request_version
        status.finished_at = record.finished_at
        status.duration_s = record.duration_s
        status.state = SlmState.READY if answer else SlmState.ERROR
        if answer is None:
            status.error_code = record.error_code
        return status, answer


def is_waiting(status: SlmStatus) -> bool:
    """Whether an answer for the current transcript is queued or running."""
    return status.state in (SlmState.QUEUED, SlmState.RUNNING)
