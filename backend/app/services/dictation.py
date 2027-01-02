"""Streaming dictation: voice activity detection, partial and final decoding.

Audio arrives as 16 kHz mono PCM16 chunks. A VAD cuts it into utterances (the physician
pauses between report lines): Silero, a speech model (adapters/asr/speech_gate.py), or an
adaptive energy threshold when faster-whisper is not installed. While an utterance is open,
the growing buffer is re-decoded every ``partial_interval_s`` for a partial transcript; when
it closes, it is decoded once more as the final segment. Decoding runs one job at a time,
finals first. With the energy VAD, an optional speech check drops utterances that hold no
speech before they reach the engine, which would otherwise invent text for them.
"""

import array
import asyncio
import contextlib
import logging
import math
import time
from collections import deque
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from app.adapters.asr.elevenlabs import Line
from app.core.errors import AppError
from app.services.interfaces import AsrEngine

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000
FRAME_BYTES = SAMPLE_RATE * 2 * 20 // 1000  # 20 ms of PCM16
BYTES_PER_S = SAMPLE_RATE * 2

PartialCallback = Callable[[int, str], Awaitable[None]]
SpeechCheck = Callable[[bytes], bool]  # blocking; run in a worker thread
SpeechProb = Callable[[bytes], float]  # streaming, per session: speech probability of a frame
FinalCallback = Callable[[int, str, datetime, datetime], Awaitable[None]]
ErrorCallback = Callable[[str, str], Awaitable[None]]


def frame_dbfs(frame: bytes) -> float:
    """RMS level of a PCM16 frame in dBFS."""
    samples = array.array("h")
    samples.frombytes(frame[: len(frame) - len(frame) % 2])
    if not samples:
        return -100.0
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    return 20 * math.log10(rms / 32768 + 1e-9)


class LineNotStoredError(Exception):
    """A line could not be stored: the session is over, its audio is needed again."""


@dataclass
class VadConfig:
    """Utterance segmentation thresholds."""

    start_frames: int = 3  # 60 ms above threshold opens an utterance
    # doctors pause mid-line (e.g. before "nhân" in a size); shorter values split one line.
    # Energy VAD default; the Silero VAD uses settings.asr_silero_end_silence_ms (1.0 s).
    end_silence_ms: int = 800
    preroll_ms: int = 300
    min_voiced_ms: int = 250  # shorter bursts (a cough, a click) are dropped
    max_utterance_s: float = 12.0
    cut_window_s: float = 2.0  # a too-long utterance is cut at the quietest frame in this window
    margin_db: float = 10.0
    floor_db: float = -48.0
    # "energy": a frame is speech when it is margin_db above the noise floor.
    # "silero": when the speech probability (SileroStream) is above silero_open, or above
    # silero_close while an utterance is open (hysteresis, as in Silero's own segmenter).
    detector: str = "energy"
    silero_open: float = 0.5
    silero_close: float = 0.35


@dataclass
class _Job:
    kind: str
    utterance: int
    audio: bytes
    started: datetime
    ended: datetime
    start: int  # bytes since the start of the dictation


class DictationSession:
    """One microphone stream bound to one report."""

    def __init__(
        self,
        engine: Callable[[], AsrEngine],
        on_partial: PartialCallback,
        on_final: FinalCallback,
        on_error: ErrorCallback,
        partial_interval_s: float = 0.6,
        vad: VadConfig | None = None,
        has_speech: SpeechCheck | None = None,
        speech_prob: SpeechProb | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        start: int = 0,
    ) -> None:
        """Create a session; decoding starts on the first utterance.

        ``start``: position in the dictation of the first byte fed; ``clock`` gives the time of
        position 0. Both matter only when a dictation goes on in a new session.
        """
        self._engine = engine
        self._on_partial = on_partial
        self._on_final = on_final
        self._on_error = on_error
        self._partial_interval = partial_interval_s
        self._cfg = vad or VadConfig()
        self._has_speech = has_speech
        self._speech_prob = speech_prob
        if self._cfg.detector == "silero" and speech_prob is None:
            raise ValueError("the silero detector needs speech_prob")
        self._speech_ok = 0  # last utterance that passed the speech check
        self._context = ""  # the last final text, for engines that use the previous line
        self._t0 = clock()
        self._pending = b""
        self._processed = start  # bytes since the start of the dictation
        self._abandoned = False
        self._delivering = False
        self._noise_db = -55.0
        self._speech_run = 0
        self._silence_run = 0
        self._preroll: deque[bytes] = deque(maxlen=self._cfg.preroll_ms // 20)
        self._utt: bytearray | None = None
        self._utt_start = 0
        self._utt_id = 0
        self._speech_flags: list[bool] = []  # per frame of the open utterance
        self._levels: list[float] = []
        self._last_partial = 0
        self._finals: deque[_Job] = deque()
        self._partial: _Job | None = None
        self._wake = asyncio.Event()
        self._worker = asyncio.create_task(self._run())

    @property
    def in_utterance(self) -> bool:
        """Whether speech is currently being captured."""
        return self._utt is not None

    def now(self) -> datetime:
        """Time of the audio consumed so far, on the clock the utterance times are given in."""
        return self._time(self._processed)

    def _time(self, offset_bytes: int) -> datetime:
        return self._t0 + timedelta(seconds=offset_bytes / BYTES_PER_S)

    @property
    def transcribing(self) -> bool:
        """Utterances are decoded as they end: there is never a whole pass to wait for."""
        return False

    @property
    def stored(self) -> int:
        """Position before which nothing is left to decode: a new session can start here."""
        if self._finals:
            return self._finals[0].start
        if self._utt is not None:
            return self._utt_start
        return self._processed - len(self._preroll) * FRAME_BYTES

    async def feed(self, pcm: bytes) -> None:
        """Consume a chunk of audio; raises LineNotStoredError once a line could not be stored."""
        if self._abandoned:
            return
        self._check_stored()
        data = self._pending + pcm
        usable = len(data) - len(data) % FRAME_BYTES
        self._pending = data[usable:]
        for i in range(0, usable, FRAME_BYTES):
            self._frame(data[i : i + FRAME_BYTES])

    def _frame(self, frame: bytes) -> None:
        cfg = self._cfg
        db = frame_dbfs(frame)
        if cfg.detector == "silero":
            assert self._speech_prob is not None
            prob = self._speech_prob(frame)
            speech = prob > (cfg.silero_close if self._utt is not None else cfg.silero_open)
        else:
            speech = db > max(self._noise_db + cfg.margin_db, cfg.floor_db)
        self._processed += len(frame)
        if self._utt is None:
            if not speech:
                self._noise_db = 0.95 * self._noise_db + 0.05 * max(db, -75.0)
            self._preroll.append(frame)
            self._speech_run = self._speech_run + 1 if speech else 0
            if self._speech_run >= cfg.start_frames:
                frames = len(self._preroll)
                self._open(b"".join(self._preroll), self._processed - frames * FRAME_BYTES,
                           [False] * (frames - self._speech_run) + [True] * self._speech_run,
                           [-100.0] * (frames - 1) + [db])  # fmt: skip
                self._preroll.clear()
            return
        self._utt.extend(frame)
        self._speech_flags.append(speech)
        self._levels.append(db)
        self._silence_run = 0 if speech else self._silence_run + 1
        duration_s = len(self._utt) / BYTES_PER_S
        if self._silence_run * 20 >= cfg.end_silence_ms:
            self._close_utterance()
        elif duration_s >= cfg.max_utterance_s:
            self._cut_long_utterance()
        elif (
            self._processed - self._last_partial
        ) / BYTES_PER_S >= self._partial_interval and duration_s >= 0.8:
            self._last_partial = self._processed
            self._partial = _Job(
                "partial",
                self._utt_id,
                bytes(self._utt),
                self._time(self._utt_start),
                self._time(self._processed),
                self._utt_start,
            )
            self._wake.set()

    def _open(self, audio: bytes, start: int, flags: list[bool], levels: list[float]) -> None:
        self._utt = bytearray(audio)
        self._utt_start = start
        self._utt_id += 1
        self._speech_flags = flags
        self._levels = levels
        self._silence_run = 0
        self._last_partial = self._processed

    def _cut_long_utterance(self) -> None:
        """Split at the quietest frame near the end instead of in the middle of a word."""
        assert self._utt is not None
        window = int(self._cfg.cut_window_s * 50)
        n = len(self._levels)
        lo = max(1, n - window)
        cut = min(range(lo, n), key=lambda i: self._levels[i])
        rest = bytes(self._utt[cut * FRAME_BYTES :])
        rest_flags, rest_levels = self._speech_flags[cut:], self._levels[cut:]
        start = self._utt_start + cut * FRAME_BYTES
        self._utt = self._utt[: cut * FRAME_BYTES]
        self._speech_flags, self._levels = self._speech_flags[:cut], self._levels[:cut]
        self._silence_run = 0
        self._close_utterance()
        self._open(rest, start, rest_flags, rest_levels)

    def _close_utterance(self) -> None:
        if self._utt is None:
            return
        # keep ~200 ms of the trailing silence
        trailing = max(0, self._silence_run * FRAME_BYTES - 10 * FRAME_BYTES)
        audio = bytes(self._utt[: len(self._utt) - trailing])
        if sum(self._speech_flags) * 20 >= self._cfg.min_voiced_ms:
            self._finals.append(
                _Job(
                    "final",
                    self._utt_id,
                    audio,
                    self._time(self._utt_start),
                    self._time(self._utt_start + len(audio)),
                    self._utt_start,
                )
            )
        if self._partial is not None and self._partial.utterance == self._utt_id:
            self._partial = None
        self._utt = None
        self._speech_run = 0
        self._wake.set()

    async def flush(self) -> None:
        """Close the open utterance (pause / stop) and wait until it is stored."""
        self._close_utterance()
        while self._finals and not self._worker.done():
            await asyncio.sleep(0.02)
        self._check_stored()

    def _check_stored(self) -> None:
        """Raise when the worker ended on a line it could not store.

        Going on would report the line, and everything said after it, as dealt with.
        """
        if self._worker.done() and not self._worker.cancelled() and not self._abandoned:
            err = self._worker.exception()
            if err is not None:
                # the name only: a database error repeats the values of its statement, patient text
                raise LineNotStoredError(type(err).__name__) from None

    async def close(self) -> None:
        """Flush and stop the decoding worker."""
        await self.flush()
        self._worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._worker

    async def abandon(self) -> int:
        """End without storing more: another session decodes again from what is stored.

        A line that is being stored right now is finished, never cut in half.
        """
        self._abandoned = True
        self._utt = None
        if not self._delivering:
            self._worker.cancel()
        # a line that could not be stored is left to the next session, like the ones after it
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await self._worker
        self._finals.clear()
        self._partial = None
        return 0

    async def _run(self) -> None:
        while not self._abandoned:
            await self._wake.wait()
            self._wake.clear()
            while not self._abandoned and (self._finals or self._partial is not None):
                if self._finals:
                    job = self._finals[0]
                    text = await self._decode(job) if await self._speech(job) else ""
                    # queued until its text is stored: ``stored`` and ``flush`` count on it
                    if text:
                        self._context = text
                        self._delivering = True
                        try:
                            await self._on_final(job.utterance, text, job.started, job.ended)
                        finally:
                            self._delivering = False
                    self._finals.popleft()
                    continue
                job = self._partial  # type: ignore[assignment]
                self._partial = None
                if (
                    job is not None
                    and job.utterance == self._utt_id
                    and self._utt is not None
                    and await self._speech(job)
                ):
                    text = await self._decode(job)
                    if text and self._utt is not None and job.utterance == self._utt_id:
                        await self._on_partial(job.utterance, text)

    async def _speech(self, job: _Job) -> bool:
        """Run the speech check; once an utterance passes, its longer versions pass too."""
        if self._has_speech is None or job.utterance == self._speech_ok:
            return True
        try:
            ok = await asyncio.to_thread(self._has_speech, job.audio)
        except Exception:  # a broken check must not silence dictation
            logger.exception("Speech check failed")
            return True
        if ok:
            self._speech_ok = job.utterance
        return ok

    async def _decode(self, job: _Job) -> str:
        try:
            engine = self._engine()
            return (await engine.transcribe(job.audio, SAMPLE_RATE, self._context)).strip()
        except AppError as err:
            await self._on_error(err.code, err.message)
        except Exception as err:  # a decoding failure must not kill the stream
            logger.exception("ASR decoding failed")
            await self._on_error("ASR_FAILED", f"{type(err).__name__}: {err}")
        return ""


StateCallback = Callable[[str], Awaitable[None]]
FallbackDecode = Callable[[bytes, int], Awaitable[None]]  # a pass and its position


class CloudAsrEngine(Protocol):
    """An engine that transcribes a whole pass and returns its sentences with times."""

    name: str

    async def transcribe_lines(
        self, audio: bytes, sample_rate_hz: int, terms: Sequence[str] | None = None
    ) -> list[Line]:
        """The audio as transcript lines; raises AsrCloudError when the API fails.

        ``terms`` are the words the engine is told to expect; None: its own list.
        """
        ...


class PassSession:
    """``cloud`` mode (ADR 0011): record a dictation pass, transcribe it once at stop.

    Nothing is decoded while the physician speaks; ``flush`` (stop or pause-free end) sends the
    recorded audio once and stores each returned sentence as a final segment, timed from the
    answer's word timestamps. When the API fails after its retries, ``fallback`` decodes the
    same audio with a local engine; without one the error is reported and the pass is dropped.
    """

    def __init__(
        self,
        engine: Callable[[], CloudAsrEngine],
        on_final: FinalCallback,
        on_error: ErrorCallback,
        on_state: StateCallback,
        fallback: FallbackDecode | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        keyterms: Sequence[str] | None = None,
        start: int = 0,
    ) -> None:
        """Create a session; nothing is sent until ``flush``.

        ``keyterms``: words of the form being dictated. ``start``: see ``DictationSession``.
        """
        self._engine = engine
        self._on_final = on_final
        self._on_error = on_error
        self._on_state = on_state
        self._fallback = fallback
        self._keyterms = keyterms
        self._t0 = clock()
        self._buffer = bytearray()
        self._pass_start = start  # bytes before the current pass
        self._stored = start
        self._utt_id = 0
        self._abandoned = False
        self._sending = asyncio.Lock()

    @property
    def in_utterance(self) -> bool:
        """Whether a pass holds audio not yet transcribed."""
        return bool(self._buffer)

    def now(self) -> datetime:
        """Time of the audio consumed so far."""
        return self._t0 + timedelta(seconds=(self._pass_start + len(self._buffer)) / BYTES_PER_S)

    @property
    def transcribing(self) -> bool:
        """Whether a pass is at the API (or the fallback) right now."""
        return self._sending.locked()

    @property
    def stored(self) -> int:
        """Position before which every pass is transcribed."""
        return self._stored

    async def feed(self, pcm: bytes) -> None:
        """Record a chunk of audio."""
        if not self._abandoned:
            self._buffer.extend(pcm)

    async def flush(self) -> None:
        """Transcribe the recorded pass and store its lines; an empty pass sends nothing."""
        async with self._sending:
            if self._buffer:
                await self._transcribe()
                self._stored = self._pass_start

    async def abandon(self) -> int:
        """End without transcribing what is recorded; a pass already sent is finished first."""
        self._abandoned = True
        async with self._sending:
            self._buffer.clear()
        return self._stored

    async def _transcribe(self) -> None:
        audio = bytes(self._buffer)
        position = self._pass_start
        start = self._t0 + timedelta(seconds=position / BYTES_PER_S)
        self._pass_start += len(audio)
        self._buffer.clear()
        await self._on_state("transcribing")
        engine = self._engine()
        audio_s = len(audio) / BYTES_PER_S
        began = time.monotonic()
        try:
            lines = await engine.transcribe_lines(audio, SAMPLE_RATE, self._keyterms)
        except AppError as err:
            logger.warning(
                "ASR %s failed after %.1fs on %.1fs of audio (%s); %s",
                getattr(engine, "name", "cloud"),
                time.monotonic() - began,
                audio_s,
                err.code,
                "local fallback" if self._fallback else "no fallback",
            )
            if self._fallback is not None:
                await self._on_state("fallback")
                await self._fallback(audio, position)
            else:
                await self._on_error(err.code, err.message)
            return
        # performance log (docker compose logs api): how long the physician waits for the text
        logger.info(
            "ASR %s ok in %.1fs: %.1fs of audio, %d lines",
            getattr(engine, "name", "cloud"),
            time.monotonic() - began,
            audio_s,
            len(lines),
        )
        for line in lines:
            self._utt_id += 1
            await self._on_final(
                self._utt_id,
                line.text,
                start + timedelta(seconds=line.start_s),
                start + timedelta(seconds=line.end_s),
            )

    async def close(self) -> None:
        """Transcribe what is left (a closed tab still keeps its dictation)."""
        await self.flush()
