"""Application error hierarchy mapped to HTTP responses in main.py."""

from typing import Any


class AppError(Exception):
    """Base class for all domain and application errors."""

    code: str = "INTERNAL_ERROR"
    http_status: int = 500

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        """Create an error with a developer-facing message and optional details."""
        super().__init__(message)
        self.message = message
        self.details = details or {}


class EmptyTranscriptError(AppError):
    """Transcript contains no usable text."""

    code = "EMPTY_TRANSCRIPT"
    http_status = 400


class ReportNotFoundError(AppError):
    """Requested report does not exist."""

    code = "REPORT_NOT_FOUND"
    http_status = 404


class AudioTooLongError(AppError):
    """Uploaded audio exceeds the configured maximum duration."""

    code = "AUDIO_TOO_LONG"
    http_status = 413


class LlmInvalidOutputError(AppError):
    """LLM output failed schema validation after retry."""

    code = "LLM_INVALID_OUTPUT"
    http_status = 502
