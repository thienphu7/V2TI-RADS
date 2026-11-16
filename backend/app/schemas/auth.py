"""Accounts, sign-in sessions and consent decisions (ADR 0009)."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

USERNAME_PATTERN = r"^[a-z0-9][a-z0-9._-]{2,31}$"
PASSWORD_MIN = 10
PASSWORD_MAX = 128


class UserCreate(BaseModel):
    """Sign-up form. The password policy is checked by the service (422 INVALID_PASSWORD)."""

    username: str = Field(pattern=USERNAME_PATTERN)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(max_length=PASSWORD_MAX)
    signup_code: str = Field(default="", max_length=128)

    @field_validator("username", mode="before")
    @classmethod
    def _lowercase(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("full_name")
    @classmethod
    def _trimmed(cls, value: str) -> str:
        return " ".join(value.split())


class SessionCreate(BaseModel):
    """Sign-in form."""

    username: str = Field(max_length=64)
    password: str = Field(max_length=PASSWORD_MAX)


class UserRead(BaseModel):
    """An account, without its password hash."""

    id: str
    username: str
    full_name: str
    created_at: datetime


class StoredUser(UserRead):
    """An account as stored; never returned by the API."""

    password_hash: str


class SessionRead(BaseModel):
    """Who is signed in, and whether a consent decision is still owed."""

    user: UserRead
    consent_pending: bool


class AuthPolicy(BaseModel):
    """What the sign-in pages need to know before anyone is signed in."""

    signup_open: bool
    signup_code_required: bool
    password_min_length: int = PASSWORD_MIN


class ConsentDecision(StrEnum):
    """What the physician chose for one purpose."""

    GRANTED = "granted"
    DECLINED = "declined"


class ConsentStatus(StrEnum):
    """Current state of one purpose; `pending` = never decided on the current notice."""

    PENDING = "pending"
    GRANTED = "granted"
    DECLINED = "declined"
    WITHDRAWN = "withdrawn"


class NoticeSection(BaseModel):
    """One titled paragraph of the notice."""

    heading: str
    body: str


class ConsentPurpose(BaseModel):
    """A purpose decided on its own (Law 91/2025/QH15, Article 9(4)(a))."""

    id: str
    title: str
    description: str


class ConsentNotice(BaseModel):
    """The notice as shown; `sha256` identifies this exact text."""

    version: str
    sha256: str
    title: str
    intro: str
    sensitive_notice: str
    sections: list[NoticeSection]
    purposes: list[ConsentPurpose]


class ConsentRecordRead(BaseModel):
    """One stored decision."""

    id: int
    purpose: str
    decision: ConsentStatus
    at: datetime
    notice_version: str
    notice_sha256: str


class VoiceConsentWrite(BaseModel):
    """A decision for every purpose of the notice the physician was shown."""

    notice_sha256: str = Field(min_length=64, max_length=64)
    decisions: dict[str, ConsentDecision]


class VoiceConsentRead(BaseModel):
    """The current notice, the state of each purpose and the physician's own history."""

    notice: ConsentNotice
    status: dict[str, ConsentStatus]
    pending: bool
    history: list[ConsentRecordRead]
