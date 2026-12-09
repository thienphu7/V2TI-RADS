import pytest

from app.messages.consent import (
    CLOUD_DEMO_NOTICE_VERSION,
    DEMO_CONTROLLER,
    VOICE_NOTICE_VERSION,
    build_voice_notice,
)

# The hospital notice users already consented to. A change here means every physician is asked
# again: only on purpose, with a new VOICE_NOTICE_VERSION.
HOSPITAL_SHA256 = "1086ee602f284cdaa67ae78b728c6eab9389c3e922e88247c3b28fec1ee43eb2"


def test_the_hospital_notice_is_unchanged() -> None:
    notice = build_voice_notice("")
    assert (notice.version, notice.sha256) == (VOICE_NOTICE_VERSION, HOSPITAL_SHA256)
    assert build_voice_notice("", "hospital").sha256 == HOSPITAL_SHA256


def test_the_cloud_demo_notice_says_where_the_data_goes() -> None:
    notice = build_voice_notice("", "cloud_demo")
    assert notice.version == CLOUD_DEMO_NOTICE_VERSION
    assert notice.sha256 != HOSPITAL_SHA256
    text = " ".join([notice.intro, *(s.body for s in notice.sections)])
    assert DEMO_CONTROLLER in text
    assert "đám mây" in text and "qua API" in text and "giả lập" in text
    # the hospital's promise does not hold on a cloud server
    assert "không chuyển ra ngoài bệnh viện" not in text
    # a free API tier may keep the text and show it to the provider's reviewers
    assert "cải thiện sản phẩm" in text and "người của nhà cung cấp" in text
    # the cloud ASR mode sends the audio itself (ADR 0011)
    assert "bản ghi âm" in text and "ElevenLabs" in text and "OpenAI" in text
    hospital = build_voice_notice("")
    assert [p.id for p in notice.purposes] == [p.id for p in hospital.purposes]


def test_an_unknown_notice_variant_is_refused() -> None:
    with pytest.raises(ValueError, match="V2R_CONSENT_NOTICE"):
        build_voice_notice("", "staging")
