"""Health and version endpoints."""

from fastapi import APIRouter, Request

from app.api.deps import get_app_settings

router = APIRouter(tags=["system"])


@router.get("/health")
async def get_health() -> dict[str, str]:
    """Return liveness status."""
    return {"status": "ok"}


@router.get("/version")
async def get_version(request: Request) -> dict[str, str]:
    """Return app, model and prompt versions, and the dictation VAD in use."""
    settings = get_app_settings(request)
    vad = getattr(request.app.state, "vad", None)
    return {
        "app": settings.app_version,
        "asr_model": settings.asr_model,
        # "silero" or "energy" (the fallback when faster-whisper is missing)
        "asr_vad": vad.config.detector if vad else "unknown",
        "slm_model": settings.slm_model,
        "prompt_extraction": settings.prompt_extraction_version,
    }


@router.get("/deployment")
async def get_deployment(request: Request) -> dict[str, bool | str]:
    """What kind of deployment this is, for the UI before sign-in (demo banner, feedback link)."""
    settings = get_app_settings(request)
    return {"demo": settings.demo_mode, "feedback_url": settings.feedback_url}
