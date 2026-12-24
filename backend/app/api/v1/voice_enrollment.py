"""Enrollment reading: the script a physician reads once, and the analysis of a recording.

The recording is 16 kHz mono PCM16 in the request body. It is decoded in memory with the ASR
engine already loaded and dropped when the request ends: never written to disk or logged.
The analysis saves nothing; variants are turned on through ``/voice-profiles``.

The reading is the physician's own voice, so the analysis needs their consent to the
`voice_profile` purpose, like building a profile does (ADR 0009). The script is text only
and needs a session, nothing more.
"""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_app_settings, get_engines, get_voice_profile_user
from app.core.config import Settings
from app.core.errors import AudioTooLongError, EmptyAudioError
from app.domain.tirads.dictation.enrollment import enrollment_script
from app.schemas.auth import UserRead
from app.schemas.voice_profiles import (
    EnrollmentAnalysisRead,
    EnrollmentLine,
    EnrollmentPhrase,
    EnrollmentScriptRead,
)
from app.services.asr_engines import AsrEngineManager
from app.services.dictation import SAMPLE_RATE
from app.services.enrollment import analyse_recording

router = APIRouter(prefix="/voice-enrollment", tags=["voice-profiles"])
Engines = Annotated[AsrEngineManager, Depends(get_engines)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
ConsentingUser = Annotated[UserRead | None, Depends(get_voice_profile_user)]
_BYTES_PER_SECOND = SAMPLE_RATE * 2  # PCM16 mono


@router.get("/script")
async def get_script(settings: AppSettings) -> EnrollmentScriptRead:
    """The reading, built from the dictation rules' own words."""
    script = enrollment_script()
    return EnrollmentScriptRead(
        version=script.version,
        word_count=script.word_count,
        max_seconds=settings.enrollment_max_audio_seconds,
        lines=[
            EnrollmentLine(
                text=line.text,
                chunks=list(line.chunks),
                phrases=[
                    EnrollmentPhrase(field_key=p.field_key, value=p.value, text=p.text)
                    for p in line.phrases
                ],
            )
            for line in script.lines
        ],
    )


@router.post("/analysis")
async def analyse(
    request: Request,
    script_version: str,
    engines: Engines,
    settings: AppSettings,
    _user: ConsentingUser,
) -> EnrollmentAnalysisRead:
    """Decode one reading with the loaded engine and judge each phrase; nothing is saved.

    403 VOICE_CONSENT_REQUIRED before any audio is read when the physician has not agreed.
    """
    limit_s = settings.enrollment_max_audio_seconds
    declared = request.headers.get("content-length")
    audio = await read_limited(
        request.stream(),
        max_bytes=limit_s * _BYTES_PER_SECOND,
        limit_s=limit_s,
        declared=int(declared) if declared and declared.isdigit() else None,
    )
    if not audio:
        raise EmptyAudioError("No audio in the request")
    engine = engines.ready_engine()  # never loads a model or switches the active one
    return await analyse_recording(engine, request.app.state.vad, audio, script_version)


async def read_limited(
    chunks: AsyncIterator[bytes], *, max_bytes: int, limit_s: int, declared: int | None = None
) -> bytes:
    """The request body, refused as soon as it is known to exceed ``max_bytes``.

    A declared length over the limit is refused before anything is read; otherwise reading
    stops at the first chunk over the limit, so an oversized upload is never held in memory.
    """
    if declared is not None and declared > max_bytes:
        raise AudioTooLongError(f"Enrollment audio exceeds {limit_s} seconds")
    body = bytearray()
    async for chunk in chunks:
        body += chunk
        if len(body) > max_bytes:
            raise AudioTooLongError(f"Enrollment audio exceeds {limit_s} seconds")
    return bytes(body)
