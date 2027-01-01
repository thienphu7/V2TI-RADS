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


class SlmInvalidOutputError(AppError):
    """SLM output failed schema validation after retry."""

    code = "SLM_INVALID_OUTPUT"
    http_status = 502


class PatientNotFoundError(AppError):
    """Requested patient does not exist."""

    code = "PATIENT_NOT_FOUND"
    http_status = 404


class PatientExistsError(AppError):
    """A patient with this PID is already in the directory."""

    code = "PATIENT_EXISTS"
    http_status = 409


class PatientRegistrationDisabledError(AppError):
    """Patients come from the hospital system here; they cannot be registered in this app."""

    code = "PATIENT_REGISTRATION_DISABLED"
    http_status = 403


class SegmentNotFoundError(AppError):
    """Requested transcript segment does not exist."""

    code = "SEGMENT_NOT_FOUND"
    http_status = 404


class TemplateNotFoundError(AppError):
    """Requested report template does not exist."""

    code = "TEMPLATE_NOT_FOUND"
    http_status = 404


class TemplateReadOnlyError(AppError):
    """Built-in templates cannot be changed; save a copy instead."""

    code = "TEMPLATE_READ_ONLY"
    http_status = 409


class TemplateInvalidError(AppError):
    """A template its form cannot print, or one that changes wording the form fixes."""

    code = "TEMPLATE_INVALID"
    http_status = 422


class ReportTemplateMissingError(AppError):
    """A report finalized before template copies were kept lost its template.

    Its signed text cannot be rebuilt: the template was deleted and no copy of it is stored.
    """

    code = "REPORT_TEMPLATE_MISSING"
    http_status = 409


class ReportFinalizedError(AppError):
    """A finalized report must be reopened before it is edited."""

    code = "REPORT_FINALIZED"
    http_status = 409


class FinalizationBlockedError(AppError):
    """The report still has errors that must be fixed before signing."""

    code = "FINALIZATION_BLOCKED"
    http_status = 409


class FormNotEnabledError(AppError):
    """The report names a form (RADS system) this deployment does not offer (V2R_FORMS)."""

    code = "FORM_NOT_ENABLED"
    http_status = 422


class FormNotReadyError(AppError):
    """The form is enabled, but its fields and findings layout are not built yet."""

    code = "FORM_NOT_READY"
    http_status = 422


class InvalidFieldError(AppError):
    """Unknown field path or a value outside the field's options."""

    code = "INVALID_FIELD"
    http_status = 422


class NoduleMovedError(AppError):
    """The nodule a write names by number is no longer the one the client showed.

    Nodule numbers follow dictation order and change when sentences are edited or deleted; a
    client that sends the anchor it displayed gets this instead of editing another nodule.
    """

    code = "NODULE_MOVED"
    http_status = 409


class ReportChangedError(AppError):
    """The case is no longer at the version this change was made on; show it again first.

    Raised when the client's ``If-Match`` is older than the stored case, and when another
    process saved the case between this request's read and its write.
    """

    code = "REPORT_CHANGED"
    http_status = 409


class ReportVersionRequiredError(AppError):
    """Signing must say which version of the case the physician has read."""

    code = "REPORT_VERSION_REQUIRED"
    http_status = 428


class ModelNotReadyError(AppError):
    """The requested ASR engine is not installed or not loaded."""

    code = "MODEL_NOT_READY"
    http_status = 503


class ReportNotFinalizedError(AppError):
    """Only a completed report can be printed."""

    code = "REPORT_NOT_FINALIZED"
    http_status = 409


class SlmUnavailableError(AppError):
    """The SLM server (Ollama) cannot be reached."""

    code = "SLM_UNAVAILABLE"
    http_status = 503


class SlmModelMissingError(AppError):
    """The configured SLM is not pulled on the server."""

    code = "SLM_MODEL_MISSING"
    http_status = 503


class SlmTimeoutError(AppError):
    """The SLM did not answer in time."""

    code = "SLM_TIMEOUT"
    http_status = 504


class VoiceProfileNotFoundError(AppError):
    """Requested voice profile (or variant of it) does not exist."""

    code = "VOICE_PROFILE_NOT_FOUND"
    http_status = 404


class VoiceVariantRejectedError(AppError):
    """A variant would be unsafe to apply (``details.reason`` says why)."""

    code = "VOICE_VARIANT_REJECTED"
    http_status = 400


class VoiceProfileChangedError(AppError):
    """The profile got a new version while this change was being made; reload and retry."""

    code = "VOICE_PROFILE_CHANGED"
    http_status = 409


class NotAuthenticatedError(AppError):
    """The request has no valid sign-in session."""

    code = "NOT_AUTHENTICATED"
    http_status = 401


class InvalidCredentialsError(AppError):
    """Unknown username or wrong password (never says which)."""

    code = "INVALID_CREDENTIALS"
    http_status = 401


class LoginThrottledError(AppError):
    """Too many failed sign-ins for this username; wait before trying again."""

    code = "LOGIN_THROTTLED"
    http_status = 429


class UsernameTakenError(AppError):
    """Another account already uses this username."""

    code = "USERNAME_TAKEN"
    http_status = 409


class SignupClosedError(AppError):
    """Accounts cannot be created on this deployment (no registration code set)."""

    code = "SIGNUP_CLOSED"
    http_status = 403


class SignupCodeInvalidError(AppError):
    """The department registration code is missing or wrong."""

    code = "SIGNUP_CODE_INVALID"
    http_status = 403


class InvalidPasswordError(AppError):
    """The password does not meet the policy."""

    code = "INVALID_PASSWORD"
    http_status = 422


class ConsentNoticeOutdatedError(AppError):
    """The decision was made on a notice that is no longer current; show it again."""

    code = "CONSENT_NOTICE_OUTDATED"
    http_status = 409


class InvalidConsentError(AppError):
    """The decision does not cover exactly the purposes of the notice."""

    code = "INVALID_CONSENT"
    http_status = 422


class VoiceConsentRequiredError(AppError):
    """The physician has not agreed to the purpose this voice feature processes data for."""

    code = "VOICE_CONSENT_REQUIRED"
    http_status = 403


class EmptyAudioError(AppError):
    """The request carried no audio."""

    code = "EMPTY_AUDIO"
    http_status = 400


class EnrollmentScriptChangedError(AppError):
    """The reading was recorded against an older version of the enrollment script."""

    code = "ENROLLMENT_SCRIPT_CHANGED"
    http_status = 409


class AsrFailedError(AppError):
    """The ASR engine failed while decoding."""

    code = "ASR_FAILED"
    http_status = 502


class AsrCloudError(AppError):
    """The cloud ASR API could not transcribe a dictation pass, after its retries."""

    code = "ASR_CLOUD_FAILED"
    http_status = 502
