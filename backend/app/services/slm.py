"""Background SLM extraction: a few reports at a time, once the physician stops dictating.

The SLM takes seconds, the rules milliseconds, so the case view never waits for it. The case
service asks for one run when a dictation session ends, and a run ``debounce_s`` after a transcript
change made outside dictation; requests for the same case collapse into one. Up to ``max_parallel``
cases are read at once, so a slow request holds up only its own case; a local model on one GPU gets
1. The same case is never read twice at once: a newer transcript waits for the run under way. A
finished run is handed to ``on_result``, which stores it with the case only if the transcript has
not changed meanwhile. ``on_result`` is a plain function called on the event loop, like every
request handler that changes a case, so none of them can interleave. Each form has its own request
(prompt, schema) and answer model; the model and the queue are shared (owner decision 8,
2026-12-09).
"""

import asyncio
import contextlib
import hashlib
import logging
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import BaseModel, ValidationError

from app.core.errors import AppError
from app.domain.common.text import with_digits
from app.forms.request import ExtractionRequest
from app.schemas.reports import SlmRecord, SlmState
from app.services.interfaces import SlmClient
from app.services.rads.base import LlmReader

logger = logging.getLogger(__name__)


def transcript_hash(lines: Sequence[str]) -> str | None:
    """Identity of a transcript as the SLM reads it; None when there is nothing to read."""
    text = transcript_text(lines)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] if text else None


def transcript_text(lines: Sequence[str]) -> str:
    """Transcript lines as dictated, one per text line: the identity of an SLM answer."""
    return "\n".join(line.strip() for line in lines if line.strip())


def slm_input(lines: Sequence[str], level_shorthand: bool = True, years: bool = False) -> str:
    """Transcript lines as the SLM reads them: through the app's number reader, like the rules.

    Spoken sizes are ambiguous as words ("năm tám" = 58, or 5 and 8) and the few-shot inputs
    are written with digits. The answer stays identified by ``transcript_hash`` of the lines
    as dictated, so a stored answer keeps matching its transcript. ``level_shorthand`` and
    ``years`` come from the form's ``LlmReader``.
    """
    read = (with_digits(line, level_shorthand, years) for line in lines if line.strip())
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
    form_id: str


class SlmRunner:
    """Queue of SLM extractions; one task on the event loop starts them, each in its own task."""

    def __init__(
        self,
        client: SlmClient,
        readers: Mapping[str, LlmReader],
        on_result: Callable[[str, SlmRecord], None],
        debounce_s: float = 1.5,
        max_parallel: int = 1,
    ) -> None:
        """Create the runner; the worker starts with the first request.

        ``readers``: request and answer model of each form the LLM reads, by form id.
        ``max_parallel``: how many reports are read at the same time.
        """
        if max_parallel < 1:
            raise ValueError("max_parallel must be at least 1")
        self.client = client
        self._readers = dict(readers)
        self._on_result = on_result
        self._debounce_s = debounce_s
        self._pending: dict[str, _Job] = {}
        self._max_parallel = max_parallel
        self._running: dict[str, str] = {}  # report id -> transcript hash being read
        self._runs: set[asyncio.Task[None]] = set()
        self._wake: asyncio.Event | None = None
        self._worker: asyncio.Task[None] | None = None

    @property
    def model(self) -> str:
        """Model name sent to the server."""
        return self.client.model

    def request_for(self, form_id: str) -> ExtractionRequest | None:
        """The request of a form; None when the LLM does not read that form."""
        reader = self._readers.get(form_id)
        return reader.request if reader else None

    def input_for(self, form_id: str, lines: Sequence[str]) -> str:
        """The transcript as the model reads it for a form."""
        reader = self._readers[form_id]
        return slm_input(lines, reader.level_shorthand, reader.years)

    def state_of(self, report_id: str, digest: str) -> SlmState | None:
        """QUEUED or RUNNING when a run for this transcript is under way, else None."""
        if self._running.get(report_id) == digest:
            return SlmState.RUNNING
        job = self._pending.get(report_id)
        return SlmState.QUEUED if job and job.transcript_hash == digest else None

    def submit(
        self,
        report_id: str,
        digest: str,
        text: str,
        delay_s: float | None,
        form_id: str,
    ) -> None:
        """Ask for a run of this transcript (replaces an older pending one for the case).

        It starts ``delay_s`` from now, or ``debounce_s`` when None; ``form_id`` picks the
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
            # a report being read keeps its newer transcript waiting until that run ends
            ready = [kv for kv in self._pending.items() if kv[0] not in self._running]
            if not ready or len(self._running) >= self._max_parallel:
                wake.clear()
                await wake.wait()
                continue
            report_id, job = min(ready, key=lambda kv: kv[1].due)
            delay = job.due - time.monotonic()
            if delay > 0:
                wake.clear()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(wake.wait(), delay)
                continue
            del self._pending[report_id]
            self._running[report_id] = job.transcript_hash
            run = asyncio.create_task(self._read(report_id, job), name="slm-run")
            self._runs.add(run)
            run.add_done_callback(self._runs.discard)

    async def _read(self, report_id: str, job: _Job) -> None:
        """Read one report and hand over its answer; its place is free again afterwards."""
        try:
            record = await self.run(job.transcript_hash, job.text, job.form_id)
        finally:
            del self._running[report_id]
            if self._wake is not None:
                self._wake.set()
        try:
            self._on_result(report_id, record)
        except Exception:
            logger.exception("storing the SLM result of %s failed", report_id)

    async def run(self, digest: str, text: str, form_id: str) -> SlmRecord:
        """One extraction; failures become a record with an error code, never an exception."""
        started = time.monotonic()
        reader = self._readers[form_id]
        request = reader.request
        answer: BaseModel | None = None
        code: str | None = None
        message: str | None = None
        messages = request.messages(text)
        for attempt in (1, 2):  # retry once when the answer does not fit the contract
            try:
                raw = await self.client.complete_json(messages, request.schema, request.options)
                answer = reader.answer.model.model_validate_json(raw)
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
        record = SlmRecord(
            transcript_hash=digest,
            model=self.model,
            request_version=request.version,
            error_code=code,
            error_message=message,
            finished_at=datetime.now(UTC),
            duration_s=duration,
        )
        return reader.answer.store(record, answer)

    async def aclose(self) -> None:
        """Stop the worker and every run under way, then close the client."""
        self._pending.clear()
        tasks = [*self._runs, *([self._worker] if self._worker else [])]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.client.aclose()
