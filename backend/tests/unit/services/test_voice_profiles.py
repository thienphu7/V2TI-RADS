"""Voice profile versions are insert-only and a stale change is refused, never merged."""

from datetime import UTC, datetime

import pytest

from app.core.errors import VoiceProfileChangedError
from app.domain.tirads.dictation.voice import VoiceVariantSpec, compile_variants
from app.schemas.voice_profiles import VoiceProfileVersion, VoiceVariantCreate
from app.services.voice_profiles import VoiceProfileService

AT = datetime(2026, 11, 15, tzinfo=UTC)


def test_a_version_number_is_written_once(store) -> None:
    store.create_voice_profile("p1", "BS Demo", AT)
    assert store.add_voice_profile_version("p1", 2, VoiceProfileVersion(), AT)
    assert not store.add_voice_profile_version("p1", 2, VoiceProfileVersion(), AT)
    assert store.get_voice_profile("p1").version == 2
    assert store.get_voice_profile("p1", 1).version == 1


def test_change_made_from_a_stale_version_is_refused(store, monkeypatch) -> None:
    service = VoiceProfileService(store, clock=lambda: AT)
    pid = service.create("BS Demo").id
    stale = service.get(pid)
    service.add_variant(
        pid, VoiceVariantCreate(field_key="nodule.lobe", value="left", heard="từ trái")
    )
    # another screen saved version 2 between this screen's read and its write
    monkeypatch.setattr(service, "get", lambda *_args, **_kw: stale)
    with pytest.raises(VoiceProfileChangedError):
        service.add_variant(
            pid, VoiceVariantCreate(field_key="nodule.lobe", value="right", heard="từ phải")
        )


def test_a_stored_variant_that_became_unsafe_is_skipped_not_applied() -> None:
    # e.g. the shared vocabulary later gained the same phrase: the standard meaning wins
    assert compile_variants([VoiceVariantSpec("nodule.lobe", "right", "thùy trái")]) == []


def test_reading_again_does_not_duplicate_a_learned_variant(store) -> None:
    service = VoiceProfileService(store, clock=lambda: AT)
    pid = service.create("BS Demo").id
    body = VoiceVariantCreate(field_key="nodule.lobe", value="left", heard="từ trái")
    first = service.add_variant(pid, body)
    again = service.add_variant(pid, body)
    assert (again.version, len(again.variants)) == (first.version, 1)
