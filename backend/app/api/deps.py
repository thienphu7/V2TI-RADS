"""Shared FastAPI dependencies (services live on app.state, built in main.create_app)."""

from fastapi import Request

from app.services.asr_engines import AsrEngineManager
from app.services.interfaces import PatientDirectory
from app.services.reports import ReportService
from app.services.voice_profiles import VoiceProfileService


def get_reports(request: Request) -> ReportService:
    """Report case service."""
    service: ReportService = request.app.state.reports
    return service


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
