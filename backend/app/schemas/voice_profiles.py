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
