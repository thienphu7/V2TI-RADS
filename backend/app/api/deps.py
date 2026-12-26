"""Shared FastAPI dependencies (services live on app.state, built in main.create_app)."""

from typing import Annotated

from fastapi import Header, Request
from starlette.requests import HTTPConnection

from app.core.config import Settings
from app.messages.consent import PURPOSE_VOICE_PROFILE
from app.schemas.auth import UserRead
from app.services.asr_engines import AsrEngineManager
from app.services.auth import SESSION_COOKIE, AuthService
from app.services.interfaces import PatientDirectory
from app.services.reports import ReportService
from app.services.voice_profiles import VoiceProfileService


def get_reports(request: Request) -> ReportService:
    """Report case service."""
    service: ReportService = request.app.state.reports
    return service


def get_seen_version(
    if_match: Annotated[
        str | None,
        Header(pattern=r'^"\d+"$', description="Version of the case that was read, in quotes"),
    ] = None,
) -> int | None:
    """The case version a change was made on; None when the client did not say."""
    return None if if_match is None else int(if_match.strip('"'))


def get_patients(request: Request) -> PatientDirectory:
    """Patient directory (ADR 0008)."""
    directory: PatientDirectory = request.app.state.patients
    return directory


def get_engines(request: Request) -> AsrEngineManager:
    """ASR engine manager."""
    manager: AsrEngineManager = request.app.state.engines
    return manager


def get_voices(request: Request) -> VoiceProfileService:
    """Voice profile service."""
    service: VoiceProfileService = request.app.state.voices
    return service


def get_app_settings(conn: HTTPConnection) -> Settings:
    """The settings the app was built with (not the process-wide default)."""
    settings: Settings = conn.app.state.settings
    return settings


def get_auth(conn: HTTPConnection) -> AuthService:
    """Accounts, sessions and consent (ADR 0009)."""
    service: AuthService = conn.app.state.auth
    return service


def get_current_user(conn: HTTPConnection) -> UserRead:
    """The signed-in user (401 NOT_AUTHENTICATED without a valid session cookie)."""
    return get_auth(conn).authenticate(conn.cookies.get(SESSION_COOKIE))


def require_user(conn: HTTPConnection) -> None:
    """Guard for the data endpoints; passes everything when V2R_AUTH_REQUIRED is off."""
    auth = get_auth(conn)
    if auth.is_required:
        auth.authenticate(conn.cookies.get(SESSION_COOKIE))


def get_session_user(conn: HTTPConnection) -> UserRead | None:
    """The signed-in user; None only when V2R_AUTH_REQUIRED is off and nobody is signed in."""
    auth = get_auth(conn)
    token = conn.cookies.get(SESSION_COOKIE)
    return auth.authenticate(token) if auth.is_required else auth.find_user(token)


def get_voice_profile_user(conn: HTTPConnection) -> UserRead | None:
    """The session user, allowed to build or use a voice profile.

    Raises 403 VOICE_CONSENT_REQUIRED unless they agreed to the `voice_profile` purpose.
    """
    user = get_session_user(conn)
    if user is not None:
        get_auth(conn).require_voice_consent(user, PURPOSE_VOICE_PROFILE)
    return user


def get_profile_user_id(conn: HTTPConnection, profile_id: str | None) -> str | None:
    """Id of the session user when a request names a voice profile, after the consent check."""
    if profile_id is None:
        return None
    user = get_voice_profile_user(conn)
    return None if user is None else user.id
