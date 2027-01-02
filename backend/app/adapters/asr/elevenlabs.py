"""Cloud engine: ElevenLabs Scribe speech-to-text over its API (KPI benchmark pick, 2026-12-08).

A dictation pass is sent whole, once, when the physician stops (``cloud`` mode): this is the
configuration measured in eval/results/2026-12-08-kpi-benchmark.md. The audio leaves this
machine; the key is never logged or put in an error message.

The answer's word timestamps cut the text into sentences, which become the transcript lines.
"""

import asyncio
import io
import re
import wave
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from app.adapters.asr.biasing import HOTWORDS
from app.core.errors import AsrCloudError

URL = "https://api.elevenlabs.io/v1/speech-to-text"
MAX_KEYTERMS = 100
SENTENCE_END = (".", "?", "!", ";")
PAUSE_S = 1.5  # a pause this long ends a sentence even without punctuation
_SPLIT = re.compile(r"(?<=[.!?;])\s+")


@dataclass(frozen=True)
class Line:
    """One transcript line and its times from the start of the audio, in seconds."""

    text: str
    start_s: float
    end_s: float


def keyterms(terms: Sequence[str] | None = None) -> list[str]:
    """The terms (None: the app's hotwords) in lower case, longest first, at most MAX_KEYTERMS."""
    lower = {t.lower() for t in (HOTWORDS if terms is None else terms)}
    return sorted(lower, key=lambda t: (-len(t.split()), t))[:MAX_KEYTERMS]


def sentences(words: list[dict[str, Any]], text: str) -> list[Line]:
    """Group the answer's words into sentences; without words, split ``text``."""
    spoken = [w for w in words if w.get("type") == "word" and str(w.get("text", "")).strip()]
    if not spoken:
        return [Line(s.strip(), 0.0, 0.0) for s in _SPLIT.split(text) if s.strip()]
    out: list[Line] = []
    cur: list[dict[str, Any]] = []
    for i, w in enumerate(spoken):
        cur.append(w)
        nxt = spoken[i + 1] if i + 1 < len(spoken) else None
        ends = str(w["text"]).rstrip().endswith(SENTENCE_END)
        paused = nxt is not None and float(nxt["start"]) - float(w["end"]) >= PAUSE_S
        if ends or paused or nxt is None:
            line = " ".join(str(x["text"]).strip() for x in cur)
            out.append(Line(line, float(cur[0]["start"]), float(cur[-1]["end"])))
            cur = []
    return out


def _wav(pcm: bytes, sample_rate_hz: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate_hz)
        w.writeframes(pcm)
    return buf.getvalue()


class ElevenLabsAsrEngine:
    """Whole-pass transcription with ElevenLabs Scribe (an ``AsrEngine`` with no local model)."""

    is_cloud = True
    RETRIES = 2
    RETRY_WAIT_S = 2.0

    def __init__(
        self,
        api_key: str,
        model: str = "scribe_v2_medical",
        timeout_s: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Configure the client; nothing is sent until audio is transcribed."""
        self.name = f"elevenlabs-{model}"
        self._key = api_key
        self._model = model
        self._timeout = timeout_s
        self._transport = transport

    def load(self) -> None:
        """Nothing to load; refuse to start without a key."""
        if not self._key:
            raise ValueError("V2R_ASR_CLOUD_API_KEY is empty")

    def unload(self) -> None:
        """Nothing to release."""

    async def transcribe(
        self,
        audio: bytes,
        sample_rate_hz: int,
        context: str = "",
        terms: Sequence[str] | None = None,
    ) -> str:
        """The whole text of the audio (``context`` is not used)."""
        return " ".join(x.text for x in await self.transcribe_lines(audio, sample_rate_hz, terms))

    async def transcribe_lines(
        self, audio: bytes, sample_rate_hz: int, terms: Sequence[str] | None = None
    ) -> list[Line]:
        """The audio as sentences with their times; raises AsrCloudError after the retries.

        ``terms``: words to expect, those of the form dictated; None: the app's hotwords.
        """
        if not audio:
            return []
        data: dict[str, str | list[str]] = {
            "model_id": self._model,
            "language_code": "vi",
            "tag_audio_events": "false",
            "diarize": "false",
            "keyterms": keyterms(terms),
        }
        files = {"file": ("dictation.wav", _wav(audio, sample_rate_hz), "audio/wav")}
        problem = ""
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self._timeout, connect=10.0), transport=self._transport
        ) as http:
            for attempt in range(self.RETRIES + 1):
                if attempt:
                    await asyncio.sleep(self.RETRY_WAIT_S * attempt)
                try:
                    r = await http.post(
                        URL, headers={"xi-api-key": self._key}, data=data, files=files
                    )
                except httpx.TransportError as err:
                    problem = type(err).__name__
                    continue
                if r.status_code == 200:
                    j = r.json()
                    return sentences(j.get("words") or [], j.get("text") or "")
                problem = f"HTTP {r.status_code}"
                if r.status_code not in (408, 429) and r.status_code < 500:
                    break  # a refused key or request: trying again changes nothing
        raise AsrCloudError(f"ElevenLabs could not transcribe the dictation ({problem})")
