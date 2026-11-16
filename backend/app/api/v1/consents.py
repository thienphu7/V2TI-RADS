"""Consent to processing the physician's own voice recordings (ADR 0009)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_auth, get_current_user
from app.schemas.auth import UserRead, VoiceConsentRead, VoiceConsentWrite
from app.services.auth import AuthService

router = APIRouter(prefix="/consents", tags=["consents"])
Auth = Annotated[AuthService, Depends(get_auth)]
User = Annotated[UserRead, Depends(get_current_user)]


@router.get("/voice")
async def get_voice_consent(user: User, auth: Auth) -> VoiceConsentRead:
    """The notice in force, the user's state per purpose and their decision history."""
    return auth.get_voice_consent(user)


@router.post("/voice")
async def decide_voice_consent(
    body: VoiceConsentWrite, request: Request, user: User, auth: Auth
) -> VoiceConsentRead:
    """Record a decision per purpose: grant, decline, or withdraw an earlier grant.

    409 CONSENT_NOTICE_OUTDATED when the notice changed since it was shown.
    """
    evidence = {
        "ip": request.client.host if request.client else "",
        "user_agent": request.headers.get("user-agent", "")[:300],
    }
    return auth.decide_voice_consent(user, body, evidence)
