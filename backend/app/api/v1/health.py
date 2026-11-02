"""Health and version endpoints."""

from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(tags=["system"])


@router.get("/health")
async def get_health() -> dict[str, str]:
    """Return liveness status."""
    return {"status": "ok"}


@router.get("/version")
async def get_version() -> dict[str, str]:
    """Return app, model and prompt versions."""
    settings = get_settings()
    return {
        "app": settings.app_version,
        "asr_model": settings.asr_model,
        "llm_model": settings.llm_model,
        "prompt_extraction": settings.prompt_extraction_version,
    }
