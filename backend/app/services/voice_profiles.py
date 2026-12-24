"""Voice profiles: create them, turn variants on and off, and give the rules of one version.

Every change inserts a new version; versions are never edited, so a report that recorded a
(profile, version) is read the same way forever.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from functools import lru_cache

from app.core.errors import (
    VoiceProfileChangedError,
    VoiceProfileNotFoundError,
    VoiceVariantRejectedError,
)
from app.domain.tirads.dictation.lexicon import CompiledRule
from app.domain.tirads.dictation.voice import VoiceVariantSpec, check_variant, compile_variants
from app.schemas.voice_profiles import (
    VoiceProfileRead,
    VoiceProfileRef,
    VoiceProfileVersion,
    VoiceVariant,
    VoiceVariantCreate,
)
from app.services.interfaces import VoiceProfileStore


class VoiceProfileService:
    """Profiles over a store that only ever inserts versions."""

    def __init__(
        self, store: VoiceProfileStore, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        """Wire the service to its store."""
        self._store = store
        self._now = clock
        # a version never changes, so its compiled rules can be kept
        self._rules = lru_cache(maxsize=64)(self._compile)

    def list_profiles(self, user_id: str | None = None) -> list[VoiceProfileRead]:
        """Profiles at their latest version; only the user's own when ``user_id`` is given."""
        return self._store.list_voice_profiles(user_id)

    def create(self, name: str, user_id: str | None = None) -> VoiceProfileRead:
        """New profile with no variants (version 1), owned by ``user_id``."""
        profile_id = str(uuid.uuid4())
        self._store.create_voice_profile(profile_id, name.strip(), self._now(), user_id)
        return self.get(profile_id)

    def get(
        self, profile_id: str, version: int | None = None, user_id: str | None = None
    ) -> VoiceProfileRead:
        """A profile at a version (latest when None).

        With ``user_id``, a profile of anyone else is reported as not found: a physician's
        confusions are theirs, and applying them to another reader would change the report.
        """
        profile = self._store.get_voice_profile(profile_id, version)
        if profile is None or (user_id is not None and profile.user_id != user_id):
            raise VoiceProfileNotFoundError(f"Voice profile {profile_id} not found")
        return profile

    def current(self, profile_id: str, user_id: str | None = None) -> VoiceProfileRef:
        """Reference to the latest version, recorded on the report it reads."""
        profile = self.get(profile_id, user_id=user_id)
        return VoiceProfileRef(id=profile.id, version=profile.version)

    def add_variant(
        self, profile_id: str, body: VoiceVariantCreate, user_id: str | None = None
    ) -> VoiceProfileRead:
        """Turn a variant on; refused when it is unsafe (see voice.check_variant)."""
        spec = VoiceVariantSpec(body.field_key, body.value, body.heard.strip())
        problem = check_variant(spec)
        if problem is not None:
            raise VoiceVariantRejectedError(
                f"Variant refused: {problem.value}", {"reason": problem.value}
            )
        profile = self.get(profile_id, user_id=user_id)
        if any(
            (v.field_key, v.value, v.heard) == (spec.field_key, spec.value, spec.heard)
            for v in profile.variants
        ):
            return profile  # already on (e.g. learned again from a second reading)
        variant = VoiceVariant(
            id=uuid.uuid4().hex[:12],
            field_key=spec.field_key,
            value=spec.value,
            heard=spec.heard,
            added_at=self._now(),
        )
        return self._next(profile, [*profile.variants, variant])

    def remove_variant(
        self, profile_id: str, variant_id: str, user_id: str | None = None
    ) -> VoiceProfileRead:
        """Turn a variant off."""
        profile = self.get(profile_id, user_id=user_id)
        kept = [v for v in profile.variants if v.id != variant_id]
        if len(kept) == len(profile.variants):
            raise VoiceProfileNotFoundError(f"Variant {variant_id} not found")
        return self._next(profile, kept)

    def rules_for(self, ref: VoiceProfileRef | None) -> list[CompiledRule]:
        """Lexicon rules of the version a report recorded (none without a profile)."""
        return [] if ref is None else self._rules(ref.id, ref.version)

    def _compile(self, profile_id: str, version: int) -> list[CompiledRule]:
        variants = self.get(profile_id, version).variants
        return compile_variants([VoiceVariantSpec(v.field_key, v.value, v.heard) for v in variants])

    def _next(self, profile: VoiceProfileRead, variants: list[VoiceVariant]) -> VoiceProfileRead:
        body = VoiceProfileVersion(variants=variants)
        if not self._store.add_voice_profile_version(
            profile.id, profile.version + 1, body, self._now()
        ):
            raise VoiceProfileChangedError(f"Voice profile {profile.id} changed; reload it")
        return self.get(profile.id)
