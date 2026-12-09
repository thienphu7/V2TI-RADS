"""Background SLM extraction: one job at a time, once the physician stops dictating.

The SLM takes seconds, the rules milliseconds, so the case view never waits for it. The case
service asks for one run when a dictation session ends, and a run ``debounce_s`` after a
transcript change made outside dictation; requests for the same case collapse into one. Only
one model call runs at a time, because the SLM shares the GPU with PhoWhisper. A finished run
is handed to ``on_result``, which stores it with the case only if the transcript has not
changed meanwhile. Each form has its own request (prompt, schema) and answer model; the model
and the queue are shared (owner decision 8, 2026-12-09).
"""

import asyncio
import contextlib
import hashlib
import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import ValidationError

from app.core.errors import AppError
from app.domain.dictation.text import with_digits
from app.ontology.prompt import ExtractionRequest
from app.schemas.extraction import TiradsExtraction
from app.schemas.forms import LUNGRADS_FORM_ID, TIRADS_FORM_ID
from app.schemas.lungrads import LungExtraction
from app.schemas.reports import SlmRecord, SlmState
from app.services.interfaces import SlmClient

logger = logging.getLogger(__name__)


def transcript_hash(lines: Sequence[str]) -> str | None:
    """Identity of a transcript as the SLM reads it; None when there is nothing to read."""
    text = transcript_text(lines)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] if text else None


def transcript_text(lines: Sequence[str]) -> str:
    """Transcript lines as dictated, one per text line: the identity of an SLM answer."""
    return "\n".join(line.strip() for line in lines if line.strip())


def slm_input(lines: Sequence[str]) -> str:
    """Transcript lines as the SLM reads them: through the app's number reader, like the rules.

    Spoken sizes are ambiguous as words ("năm tám" = 58, or 5 and 8) and the few-shot inputs
    are written with digits. The answer stays identified by ``transcript_hash`` of the lines
    as dictated, so a stored answer keeps matching its transcript.
    """
    read = (with_digits(line) for line in lines if line.strip())
    return "\n".join(line for line in read if line)


def _describe_invalid_answer(err: ValidationError) -> str:
    """Where and how an SLM answer broke the contract, without the values it held.

    Example: ``nodules.0.size.length_mm: float_parsing``. The answer is derived from the dictated
    transcript, so its values must never reach logs or stored records; ``str(err)`` would quote
    them. Only the field path and the error type are kept, and an unexpected key is reported by
    its parent path, since the key itself is model output.
    """
    parts = []
    for error in err.errors(include_url=False, include_context=False, include_input=False):
        loc = error["loc"][:-1] if error["type"] == "extra_forbidden" else error["loc"]
        parts.append(f"{'.'.join(str(p) for p in loc) or '<root>'}: {error['type']}")
    return "; ".join(parts)[:500]


@dataclass
class _Job:
    transcript_hash: str
    text: str
    due: float
    form_id: str = TIRADS_FORM_ID


# answer model of each form read by the LLM
_ANSWERS: dict[str, type[TiradsExtraction] | type[LungExtraction]] = {
    TIRADS_FORM_ID: TiradsExtraction,
    LUNGRADS_FORM_ID: LungExtraction,
}


class SlmRunner:
    """Queue of SLM extractions with a single worker on the event loop."""

    def __init__(
        self,
        client: SlmClient,
        request: ExtractionRequest,
        on_result: Callable[[str, SlmRecord], None],
        debounce_s: float = 1.5,
        form_requests: dict[str, ExtractionRequest] | None = None,
    ) -> None:
        """Create the runner; the worker starts with the first request.

        ``request`` is the TI-RADS request; ``form_requests`` those of the other enabled forms
        read by the LLM (Lung-RADS).
        """
        self.client = client
        self.request = request
        self._requests = {TIRADS_FORM_ID: request, **(form_requests or {})}
        self._on_result = on_result
        self._debounce_s = debounce_s
        self._pending: dict[str, _Job] = {}
        self._running: tuple[str, str] | None = None
        self._wake: asyncio.Event | None = None
        self._worker: asyncio.Task[None] | None = None

    @property
    def model(self) -> str:
        """Model name sent to the server."""
        return self.client.model

    def request_for(self, form_id: str) -> ExtractionRequest | None:
        """The request of a form; None when the LLM does not read that form."""
        return self._requests.get(form_id) if form_id in _ANSWERS else None

    def state_of(self, report_id: str, digest: str) -> SlmState | None:
        """QUEUED or RUNNING when a run for this transcript is under way, else None."""
        if self._running == (report_id, digest):
            return SlmState.RUNNING
        job = self._pending.get(report_id)
        return SlmState.QUEUED if job and job.transcript_hash == digest else None

    def submit(
        self,
        report_id: str,
        digest: str,
        text: str,
        delay_s: float | None = None,
        form_id: str = TIRADS_FORM_ID,
    ) -> None:
        """Ask for a run of this transcript (replaces an older pending one for the case).

        It starts ``delay_s`` from now, or ``debounce_s`` when not given; ``form_id`` picks the
        request (a form without one is not run).
        """
        if self.request_for(form_id) is None:
            logger.warning("no SLM request for form %s; run skipped", form_id)
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # called outside the event loop (e.g. a plain unit test)
            logger.debug("no event loop; SLM run for %s skipped", report_id)
            return
        delay = self._debounce_s if delay_s is None else delay_s
        self._pending[report_id] = _Job(digest, text, time.monotonic() + delay, form_id)
        if self._worker is None or self._worker.done():
            self._wake = asyncio.Event()
            self._worker = loop.create_task(self._work(), name="slm-worker")
        assert self._wake is not None
        self._wake.set()

    def discard(self, report_id: str) -> None:
        """Drop a pending run for the case; one already running finishes and is judged then."""
        self._pending.pop(report_id, None)

    async def _work(self) -> None:
        assert self._wake is not None
        wake = self._wake
        while True:
            if not self._pending:
                wake.clear()
                await wake.wait()
                continue
            report_id, job = min(self._pending.items(), key=lambda kv: kv[1].due)
            delay = job.due - time.monotonic()
            if delay > 0:
                wake.clear()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(wake.wait(), delay)
                continue
            del self._pending[report_id]
            self._running = (report_id, job.transcript_hash)
            try:
                record = await self.run(job.transcript_hash, job.text, job.form_id)
            finally:
                self._running = None
            try:
                self._on_result(report_id, record)
            except Exception:
                logger.exception("storing the SLM result of %s failed", report_id)

    async def run(self, digest: str, text: str, form_id: str = TIRADS_FORM_ID) -> SlmRecord:
        """One extraction; failures become a record with an error code, never an exception."""
        started = time.monotonic()
        request = self.request_for(form_id) or self.request
        answer_model = _ANSWERS[form_id]
        extraction: TiradsExtraction | LungExtraction | None = None
        code: str | None = None
        message: str | None = None
        messages = request.messages(text)
        for attempt in (1, 2):  # retry once when the answer does not fit the contract
            try:
                raw = await self.client.complete_json(messages, request.schema, request.options)
                extraction = answer_model.model_validate_json(raw)
                code = message = None
                break
            except ValidationError as err:
                code, message = "SLM_INVALID_OUTPUT", _describe_invalid_answer(err)
                logger.warning("SLM answer invalid (attempt %d): %s", attempt, message)
            except AppError as err:
                code, message = err.code, err.message
                break
            except Exception as err:  # never let the worker die on an unexpected failure
                logger.exception("SLM run failed")
                code, message = "SLM_ERROR", f"{type(err).__name__}: {err}"[:500]
                break
        duration = round(time.monotonic() - started, 2)
        logger.info("SLM %s %s in %.1fs", self.model, code or "ok", duration)
        return SlmRecord(
            transcript_hash=digest,
            model=self.model,
            request_version=request.version,
            extraction=extraction if isinstance(extraction, TiradsExtraction) else None,
            lungrads_extraction=extraction if isinstance(extraction, LungExtraction) else None,
            error_code=code,
            error_message=message,
            finished_at=datetime.now(UTC),
            duration_s=duration,
        )

    async def aclose(self) -> None:
        """Stop the worker and close the client."""
        if self._worker is not None:
            self._worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._worker
        await self.client.aclose()
