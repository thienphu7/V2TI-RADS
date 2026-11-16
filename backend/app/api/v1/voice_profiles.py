"""Voice profile endpoints: profiles and the variants turned on in them."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import get_voices
from app.schemas.voice_profiles import VoiceProfileCreate, VoiceProfileRead, VoiceVariantCreate
from app.services.voice_profiles import VoiceProfileService

router = APIRouter(prefix="/voice-profiles", tags=["voice-profiles"])
Service = Annotated[VoiceProfileService, Depends(get_voices)]


@router.get("")
async def list_profiles(service: Service) -> list[VoiceProfileRead]:
    """All profiles at their latest version, by name."""
    return service.list_profiles()


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_profile(body: VoiceProfileCreate, service: Service) -> VoiceProfileRead:
    """New profile without variants (version 1)."""
    return service.create(body.name)


@router.get("/{profile_id}")
async def get_profile(profile_id: str, service: Service) -> VoiceProfileRead:
    """A profile at its latest version."""
    return service.get(profile_id)


@router.post("/{profile_id}/variants", status_code=status.HTTP_201_CREATED)
async def add_variant(
    profile_id: str, body: VoiceVariantCreate, service: Service
) -> VoiceProfileRead:
    """Turn a variant on; the profile moves to a new version."""
    return service.add_variant(profile_id, body)


@router.delete("/{profile_id}/variants/{variant_id}")
async def remove_variant(profile_id: str, variant_id: str, service: Service) -> VoiceProfileRead:
    """Turn a variant off; the profile moves to a new version."""
    return service.remove_variant(profile_id, variant_id)
