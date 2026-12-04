"""Accounts, sign-in sessions and the consent record (ADR 0009)."""

import hashlib
import hmac
import logging
import secrets
import threading
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.errors import (
    ConsentNoticeOutdatedError,
    InvalidConsentError,
    InvalidCredentialsError,
    InvalidPasswordError,
    LoginThrottledError,
    NotAuthenticatedError,
    SignupClosedError,
    SignupCodeInvalidError,
    VoiceConsentRequiredError,
)
from app.core.passwords import hash_password, verify_password
from app.messages.consent import build_voice_notice
from app.schemas.auth import (
    PASSWORD_MIN,
    AuthPolicy,
    ConsentDecision,
    ConsentNotice,
    ConsentStatus,
    SessionCreate,
    StoredUser,
    UserCreate,
    UserRead,
    VoiceConsentRead,
    VoiceConsentWrite,
)
from app.services.interfaces import AuthStore

logger = logging.getLogger(__name__)

SESSION_COOKIE = "v2t_session"
MAX_FAILED_LOGINS = 5
LOCKOUT = timedelta(minutes=15)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii", "ignore")).hexdigest()


class AuthService:
    """Sign-up, sign-in and consent decisions over the store."""

    def __init__(self, store: AuthStore, settings: Settings) -> None:
        """Read the sign-in settings once; the notice is fixed for the life of the process."""
        self._store = store
        self.is_required = settings.auth_required
        self.session_ttl = timedelta(hours=settings.auth_session_hours)
        self.is_cookie_secure = settings.auth_cookie_secure
        self._signup_code = settings.signup_code
        self._is_signup_open = bool(settings.signup_code) or settings.env == "dev"
        self._scrypt_n = settings.auth_scrypt_n
        self._notice = build_voice_notice(settings.data_controller, settings.consent_notice)
        # verified against for unknown usernames, so both failures take the same time
        self._decoy_hash = hash_password(secrets.token_urlsafe(16), self._scrypt_n)
        # failed sign-ins per username: (count, time of the last one); in memory, per process
        self._failures: dict[str, tuple[int, datetime]] = {}
        self._failures_lock = threading.Lock()

    # -- accounts ----------------------------------------------------------------
    def get_policy(self) -> AuthPolicy:
        """Whether accounts can be created here and what the form must ask for."""
        return AuthPolicy(
            signup_open=self._is_signup_open, signup_code_required=bool(self._signup_code)
        )

    def sign_up(self, form: UserCreate) -> UserRead:
        """Create an account (403 when sign-up is closed or the code is wrong)."""
        if not self._is_signup_open:
            raise SignupClosedError("Accounts are created by the department administrator")
        if self._signup_code and not hmac.compare_digest(
            form.signup_code.encode(), self._signup_code.encode()
        ):
            raise SignupCodeInvalidError("Wrong department registration code")
        if len(form.password) < PASSWORD_MIN:
            raise InvalidPasswordError(f"The password needs at least {PASSWORD_MIN} characters")
        if form.password.lower() == form.username:
            raise InvalidPasswordError("The password must differ from the username")
        user = StoredUser(
            id=str(uuid.uuid4()),
            username=form.username,
            full_name=form.full_name,
            password_hash=hash_password(form.password, self._scrypt_n),
            created_at=datetime.now(UTC),
        )
        self._store.create_user(user)
        logger.info("Account created: %s", user.id)
        return UserRead.model_validate(user.model_dump())

    def sign_in(self, form: SessionCreate) -> UserRead:
        """Check the password (401 INVALID_CREDENTIALS, 429 after repeated failures)."""
        username = form.username.strip().lower()
        self._check_throttle(username)
        user = self._store.get_user_by_username(username)
        valid = verify_password(form.password, user.password_hash if user else self._decoy_hash)
        if user is None or not valid:
            self._record_failure(username)
            raise InvalidCredentialsError("Wrong username or password")
        with self._failures_lock:
            self._failures.pop(username, None)
        return UserRead.model_validate(user.model_dump())

    def _check_throttle(self, username: str) -> None:
        with self._failures_lock:
            count, last = self._failures.get(username, (0, datetime.now(UTC)))
            if count < MAX_FAILED_LOGINS:
                return
            wait = last + LOCKOUT - datetime.now(UTC)
            if wait <= timedelta(0):
                del self._failures[username]
                return
        raise LoginThrottledError(
            "Too many failed sign-ins; try again later",
            {"retry_after_s": int(wait.total_seconds())},
        )

    def _record_failure(self, username: str) -> None:
        with self._failures_lock:
            count, _ = self._failures.get(username, (0, datetime.now(UTC)))
            self._failures[username] = (count + 1, datetime.now(UTC))

    # -- sessions ----------------------------------------------------------------
    def open_session(self, user: UserRead) -> str:
        """Start a session and return its token (to be set as the session cookie)."""
        self._store.delete_expired_sessions()
        token = secrets.token_urlsafe(32)
        self._store.create_session(
            _token_hash(token), user.id, datetime.now(UTC) + self.session_ttl
        )
        return token

    def authenticate(self, token: str | None) -> UserRead:
        """The user of a session token (401 NOT_AUTHENTICATED when missing or expired)."""
        user = self.find_user(token)
        if user is None:
            raise NotAuthenticatedError("Sign in to continue")
        return user

    def find_user(self, token: str | None) -> UserRead | None:
        """The user of a session token, or None when it is missing or expired."""
        user = self._store.get_session_user(_token_hash(token)) if token else None
        return None if user is None else UserRead.model_validate(user.model_dump())

    def close_session(self, token: str | None) -> None:
        """End a session; unknown tokens are ignored."""
        if token:
            self._store.delete_session(_token_hash(token))

    # -- consent -----------------------------------------------------------------
    @property
    def notice(self) -> ConsentNotice:
        """The voice-data notice in force."""
        return self._notice

    def get_voice_consent(self, user: UserRead) -> VoiceConsentRead:
        """The notice, the state of each purpose and the user's decision history."""
        history = self._store.list_consent_records(user.id)
        status = {p.id: ConsentStatus.PENDING for p in self._notice.purposes}
        # newest first: the first decision met for a purpose is its current one, and it counts
        # only when it was made on the notice in force
        seen: set[str] = set()
        for record in history:
            if record.purpose in status and record.purpose not in seen:
                seen.add(record.purpose)
                if record.notice_sha256 == self._notice.sha256:
                    status[record.purpose] = record.decision
        return VoiceConsentRead(
            notice=self._notice,
            status=status,
            pending=ConsentStatus.PENDING in status.values(),
            history=history,
        )

    def require_voice_consent(self, user: UserRead, purpose: str) -> None:
        """Raise 403 VOICE_CONSENT_REQUIRED unless the user's current answer is `granted`."""
        if self.get_voice_consent(user).status.get(purpose) is not ConsentStatus.GRANTED:
            raise VoiceConsentRequiredError(
                "This needs the physician's consent to processing their voice data",
                {"purpose": purpose},
            )

    def has_pending_consent(self, user: UserRead) -> bool:
        """True while a purpose of the current notice has no decision."""
        return self.get_voice_consent(user).pending

    def decide_voice_consent(
        self, user: UserRead, form: VoiceConsentWrite, evidence: Mapping[str, str]
    ) -> VoiceConsentRead:
        """Record an explicit decision for every purpose; nothing is assumed for a missing one."""
        if form.notice_sha256 != self._notice.sha256:
            raise ConsentNoticeOutdatedError("The notice changed; read the current one")
        purposes = {p.id for p in self._notice.purposes}
        if set(form.decisions) != purposes:
            raise InvalidConsentError(
                "A decision is needed for each purpose", {"purposes": sorted(purposes)}
            )
        current = self.get_voice_consent(user).status
        decisions: dict[str, ConsentStatus] = {}
        for purpose, decision in form.decisions.items():
            if decision is ConsentDecision.GRANTED:
                new = ConsentStatus.GRANTED
            elif current[purpose] in (ConsentStatus.GRANTED, ConsentStatus.WITHDRAWN):
                new = ConsentStatus.WITHDRAWN
            else:
                new = ConsentStatus.DECLINED
            # an unchanged answer is not a new decision; the first one keeps its timestamp
            if new is not current[purpose]:
                decisions[purpose] = new
        if decisions:
            who = {"username": user.username, "full_name": user.full_name, "method": "web_form"}
            self._store.add_consent_records(user.id, self._notice, decisions, {**who, **evidence})
        return self.get_voice_consent(user)
