"""Voice profile endpoints: a physician's own profiles and the variants turned on in them.

A profile belongs to the account that created it and is invisible to everyone else. Creating
one or turning a variant on needs the physician's consent to the `voice_profile` purpose
(ADR 0009); reading a profile and turning a variant off do not, so a physician who withdrew
can still see and clear what was kept.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import get_session_user, get_voice_profile_user, get_voices
from app.schemas.auth import UserRead
from app.schemas.voice_profiles import VoiceProfileCreate, VoiceProfileRead, VoiceVariantCreate
from app.services.voice_profiles import VoiceProfileService

router = APIRouter(prefix="/voice-profiles", tags=["voice-profiles"])
Service = Annotated[VoiceProfileService, Depends(get_voices)]
Owner = Annotated[UserRead | None, Depends(get_session_user)]
ConsentingOwner = Annotated[UserRead | None, Depends(get_voice_profile_user)]


def _id(user: UserRead | None) -> str | None:
    return None if user is None else user.id


@router.get("")
async def list_profiles(service: Service, user: Owner) -> list[VoiceProfileRead]:
    """The user's profiles at their latest version, by name."""
    return service.list_profiles(_id(user))


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_profile(
    body: VoiceProfileCreate, service: Service, user: ConsentingOwner
) -> VoiceProfileRead:
    """New profile without variants (version 1); 403 VOICE_CONSENT_REQUIRED without consent."""
    return service.create(body.name, _id(user))


@router.get("/{profile_id}")
async def get_profile(profile_id: str, service: Service, user: Owner) -> VoiceProfileRead:
    """A profile at its latest version (404 for a profile of another user)."""
    return service.get(profile_id, user_id=_id(user))


@router.post("/{profile_id}/variants", status_code=status.HTTP_201_CREATED)
async def add_variant(
    profile_id: str, body: VoiceVariantCreate, service: Service, user: ConsentingOwner
) -> VoiceProfileRead:
    """Turn a variant on; the profile moves to a new version."""
    return service.add_variant(profile_id, body, _id(user))


@router.delete("/{profile_id}/variants/{variant_id}")
async def remove_variant(
    profile_id: str, variant_id: str, service: Service, user: Owner
) -> VoiceProfileRead:
    """Turn a variant off; the profile moves to a new version."""
    return service.remove_variant(profile_id, variant_id, _id(user))
