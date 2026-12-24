"""Decode one enrollment reading and say what it teaches; the audio is never stored.

The reading goes through the same utterance cutting (VAD) and engine as live dictation, so the
confusions found are the ones dictation will meet. Only the engine already loaded is used:
enrollment never loads a model or switches the active engine, so it cannot slow down or change
a working session.
"""

from app.core.errors import AsrFailedError, EnrollmentScriptChangedError
from app.domain.tirads.dictation.enrollment import (
    MIN_READING_MATCH,
    PhraseStatus,
    analyse_reading,
    enrollment_script,
    reading_match,
)
from app.schemas.voice_profiles import EnrollmentAnalysisRead, EnrollmentPhraseResult
from app.services.asr_engines import DictationVad
from app.services.dictation import DictationSession
from app.services.interfaces import AsrEngine, LocalAsrEngine

_CHUNK_BYTES = 3200  # 100 ms of 16 kHz PCM16, as the UI streams it
_NO_PARTIALS_S = 1e9  # the reading is decoded once per utterance, without live partials


async def transcribe_reading(engine: AsrEngine, vad: DictationVad, audio: bytes) -> str:
    """The reading as dictation would write it: utterance finals joined in order."""
    finals: list[str] = []
    errors: list[tuple[str, str]] = []

    async def on_final(_utterance: int, text: str, *_times: object) -> None:
        finals.append(text)

    async def on_partial(_utterance: int, _text: str) -> None:
        return None

    async def on_error(code: str, message: str) -> None:
        errors.append((code, message))

    session = DictationSession(
        engine=lambda: engine,
        on_partial=on_partial,
        on_final=on_final,
        on_error=on_error,
        partial_interval_s=_NO_PARTIALS_S,
        vad=vad.config,
        has_speech=vad.has_speech,
        speech_prob=vad.speech_prob() if vad.speech_prob else None,
    )
    try:
        for start in range(0, len(audio), _CHUNK_BYTES):
            await session.feed(audio[start : start + _CHUNK_BYTES])
    finally:
        await session.close()
    if errors and not finals:
        code, message = errors[0]
        raise AsrFailedError(message, {"asr_code": code})
    return " ".join(finals)


async def analyse_recording(
    engine: LocalAsrEngine, vad: DictationVad, audio: bytes, script_version: str
) -> EnrollmentAnalysisRead:
    """Decode a reading of the current script and judge every phrase; nothing is saved."""
    script = enrollment_script()
    if script_version != script.version:
        raise EnrollmentScriptChangedError(
            "The enrollment script changed; reload it and read again",
            {"current_version": script.version},
        )
    written = await transcribe_reading(engine, vad, audio)
    results = analyse_reading(script, written)
    match = reading_match(script, written)
    good = {PhraseStatus.HEARD, PhraseStatus.KNOWN}
    return EnrollmentAnalysisRead(
        script_version=script.version,
        engine=engine.name,
        heard_text=written,
        reading_match=round(match, 3),
        learnable=match >= MIN_READING_MATCH,
        heard_count=sum(r.status in good for r in results),
        total=len(results),
        phrases=[
            EnrollmentPhraseResult(
                field_key=r.phrase.field_key,
                value=r.phrase.value,
                expected=r.phrase.text,
                heard=r.heard,
                status=r.status.value,
                problem=None if r.problem is None else r.problem.value,
            )
            for r in results
        ],
    )
