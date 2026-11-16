"""Voice profiles: one physician's ASR confusions, kept in insert-only versions."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class VoiceVariant(BaseModel):
    """ASR wrote ``heard`` where this physician said ``value`` of ``field_key``."""

    model_config = ConfigDict(frozen=True)

    id: str
    field_key: str
    value: str
    heard: str
    added_at: datetime


class VoiceProfileVersion(BaseModel):
    """The variants in force from one version of a profile."""

    variants: list[VoiceVariant] = []


class VoiceProfileRead(BaseModel):
    """A profile at one version (the latest unless a report asked for its own)."""

    id: str
    name: str
    created_at: datetime
    # the account that owns it; None for a profile made before accounts existed
    user_id: str | None = None
    version: int
    variants: list[VoiceVariant]


class VoiceProfileCreate(BaseModel):
    """New, empty profile."""

    name: str = Field(min_length=1, max_length=100)


class VoiceVariantCreate(BaseModel):
    """Variant to turn on; the profile moves to a new version."""

    field_key: str = Field(min_length=1, max_length=64)
    value: str = Field(min_length=1, max_length=64)
    heard: str = Field(min_length=1, max_length=200)


class VoiceProfileRef(BaseModel):
    """The profile version a report's transcript is read with."""

    model_config = ConfigDict(frozen=True)

    id: str
    version: int


class EnrollmentPhrase(BaseModel):
    """One value of one field, as the enrollment reading says it."""

    field_key: str
    value: str
    text: str


class EnrollmentLine(BaseModel):
    """One sentence of the enrollment reading; ``chunks`` are its reading groups (same words)."""

    text: str
    chunks: list[str]
    phrases: list[EnrollmentPhrase]


class EnrollmentScriptRead(BaseModel):
    """The enrollment reading; send ``version`` back with the recording."""

    version: str
    word_count: int
    max_seconds: int  # longest reading the analysis accepts
    lines: list[EnrollmentLine]


class EnrollmentPhraseResult(BaseModel):
    """What ASR wrote for one phrase of the reading.

    ``status``: heard (as said), known (misheard, the shared rules already read it right),
    proposed (a variant ``heard`` -> ``value`` would fix it), refused (must not be learned,
    ``problem`` says why) or missed (nothing written).
    """

    field_key: str
    value: str
    expected: str
    heard: str
    status: str
    problem: str | None = None


class EnrollmentAnalysisRead(BaseModel):
    """Result of one recorded reading; nothing is saved (variants are turned on separately)."""

    script_version: str
    engine: str
    heard_text: str
    # share of the script's words written exactly
    reading_match: float
    learnable: bool  # False: the reading did not match the script, nothing is proposed (read again)
    heard_count: int
    total: int
    phrases: list[EnrollmentPhraseResult]
