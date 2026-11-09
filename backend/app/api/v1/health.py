"""Health and version endpoints."""

from fastapi import APIRouter, Request

from app.core.config import get_settings

router = APIRouter(tags=["system"])


@router.get("/health")
async def get_health() -> dict[str, str]:
    """Return liveness status."""
    return {"status": "ok"}


@router.get("/version")
async def get_version(request: Request) -> dict[str, str]:
    """Return app, model and prompt versions, and the dictation VAD in use."""
    settings = get_settings()
    vad = getattr(request.app.state, "vad", None)
    return {
        "app": settings.app_version,
        "asr_model": settings.asr_model,
        # "silero" or "energy" (the fallback when faster-whisper is missing)
        "asr_vad": vad.config.detector if vad else "unknown",
        "llm_model": settings.llm_model,
        "prompt_extraction": settings.prompt_extraction_version,
    }
