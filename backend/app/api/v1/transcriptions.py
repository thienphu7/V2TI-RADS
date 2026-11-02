"""Transcription endpoints (audio to text)."""

from fastapi import APIRouter

router = APIRouter(prefix="/transcriptions", tags=["transcriptions"])

# TODO(sv3, #3): POST /transcriptions — accept multipart audio, return transcript.
