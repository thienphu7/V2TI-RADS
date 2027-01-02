"""Enrollment reading over the API: the script, and the analysis of one recorded reading."""

from collections.abc import Sequence

import pytest

from app.adapters.asr.fake import FakeAsrEngine
from app.domain.tirads.dictation.enrollment import enrollment_script
from tests.conftest import decide_voice_consent
from tests.helpers import API, create_report, first_lobe, say, utterance

SCRIPT = " ".join(line.text for line in enrollment_script().lines)


@pytest.fixture
def fake_engine(request) -> FakeAsrEngine:
    # what ASR writes for this physician's reading: one lobe misheard (a test may pass its own)
    written = getattr(request, "param", None)
    return FakeAsrEngine(
        written if written is not None else SCRIPT.replace("thùy trái", "từ trái", 1)
    )


def grant_voice_consent(client) -> None:
    r = decide_voice_consent(client, voice_profile="granted", voice_model_training="declined")
    assert r.status_code == 200, r.text


@pytest.fixture
def client(client):
    # the reading is the physician's own voice: analysing it needs their consent (ADR 0009)
    grant_voice_consent(client)
    return client


def test_script_lists_lines_phrases_and_a_version(client) -> None:
    body = client.get(f"{API}/voice-enrollment/script").json()
    assert body["version"] and body["word_count"] == enrollment_script().word_count
    assert body["lines"][0]["text"] == enrollment_script().lines[0].text
    assert {"field_key", "value", "text"} <= set(body["lines"][0]["phrases"][0])


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_analysis_decodes_the_reading_and_proposes_variants_without_saving(client) -> None:
    version = client.get(f"{API}/voice-enrollment/script").json()["version"]
    res = client.post(
        f"{API}/voice-enrollment/analysis?script_version={version}",
        content=utterance(1.2),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    proposed = [p for p in body["phrases"] if p["status"] == "proposed"]
    assert [(p["field_key"], p["value"], p["heard"]) for p in proposed] == [
        ("nodule.lobe", "left", "từ trái")
    ]
    assert body["total"] == len(body["phrases"])
    assert body["heard_count"] == body["total"] - 1
    # analysis only: nothing is stored, no profile is created
    assert client.get(f"{API}/voice-profiles").json() == []


def test_analysis_of_an_outdated_script_is_refused(client) -> None:
    res = client.post(
        f"{API}/voice-enrollment/analysis?script_version=old",
        content=utterance(1.2),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "ENROLLMENT_SCRIPT_CHANGED"


def test_empty_or_too_long_audio_is_refused(client) -> None:
    version = client.get(f"{API}/voice-enrollment/script").json()["version"]
    url = f"{API}/voice-enrollment/analysis?script_version={version}"
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post(url, content=b"", headers=headers).status_code == 400
    too_long = b"\x00\x00" * 16000 * 121
    assert client.post(url, content=too_long, headers=headers).status_code == 413


def test_an_oversized_upload_is_stopped_at_the_limit_not_read_to_the_end() -> None:
    import asyncio

    from app.api.v1.voice_enrollment import read_limited
    from app.core.errors import AudioTooLongError

    sent = 0

    async def endless():
        nonlocal sent
        while True:
            sent += 1000
            yield b"\x00" * 1000

    async def run() -> None:
        await read_limited(endless(), max_bytes=5000, limit_s=1)

    with pytest.raises(AudioTooLongError):
        asyncio.run(run())
    assert sent <= 6000  # stopped at the first chunk over the limit


def test_a_declared_length_over_the_limit_is_refused_before_reading() -> None:
    import asyncio

    from app.api.v1.voice_enrollment import read_limited
    from app.core.errors import AudioTooLongError

    read = False

    async def body():
        nonlocal read
        read = True
        yield b"\x00\x00"

    async def run() -> None:
        await read_limited(body(), max_bytes=5000, limit_s=1, declared=5001)

    with pytest.raises(AudioTooLongError):
        asyncio.run(run())
    assert read is False


# --- the whole physician flow and its failure paths -----------------------------------------

HEADERS = {"Content-Type": "application/octet-stream"}


def analyse(client, audio: bytes):
    version = client.get(f"{API}/voice-enrollment/script").json()["version"]
    return client.post(
        f"{API}/voice-enrollment/analysis?script_version={version}", content=audio, headers=HEADERS
    )


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_a_reading_teaches_the_profile_and_the_next_dictation_uses_it(client) -> None:
    """Read the script once, save what it proposes, then dictate: the misheard lobe is filled."""
    proposed = [
        p for p in analyse(client, utterance(1.2)).json()["phrases"] if p["status"] == "proposed"
    ]
    assert proposed, "the reading must propose the misheard lobe"

    pid = client.post(f"{API}/voice-profiles", json={"name": "Hồ sơ giọng"}).json()["id"]
    for p in proposed:  # what the UI saves: every proposal must be accepted by the profile
        res = client.post(
            f"{API}/voice-profiles/{pid}/variants",
            json={"field_key": p["field_key"], "value": p["value"], "heard": p["heard"]},
        )
        assert res.status_code == 201, res.text

    line = "từ trái có nhân đặc giảm âm"
    view = say(client, create_report(client), line, profile_id=pid)
    assert first_lobe(view) == "left"
    assert view["fields"]["nodules.1.lobe"]["status"] == "suggested"  # a suggestion, not confirmed
    plain = say(client, create_report(client), line)
    assert first_lobe(plain) != "left"  # without the profile dictation is unchanged


def test_silence_teaches_nothing(client) -> None:
    res = analyse(client, b"\x00\x00" * 16000 * 2)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["heard_count"] == 0 and body["reading_match"] == 0
    assert {p["status"] for p in body["phrases"]} == {"missed"}
    assert client.get(f"{API}/voice-profiles").json() == []


@pytest.mark.parametrize("fake_engine", ["hôm nay trời đẹp tôi đi chợ mua rau"], indirect=True)
def test_reading_something_else_teaches_nothing(client) -> None:
    body = analyse(client, utterance(1.2)).json()
    assert body["reading_match"] < 0.6
    assert not [p for p in body["phrases"] if p["status"] == "proposed"]


def test_analysis_waits_for_a_loaded_engine_and_never_loads_one(make_client, fake_engine) -> None:
    with make_client(fake_engine, preload=False) as client:
        grant_voice_consent(client)
        res = analyse(client, utterance(1.2))
        assert res.status_code == 503, res.text
        assert res.json()["error"]["code"] == "MODEL_NOT_READY"
        states = {e["mode"]: e["state"] for e in client.get(f"{API}/asr/engines").json()["engines"]}
        assert states["fast"] != "ready"  # enrollment did not load the model


class _BrokenEngine(FakeAsrEngine):
    async def transcribe(
        self,
        audio: bytes,
        sample_rate_hz: int,
        context: str = "",
        terms: Sequence[str] | None = None,
    ) -> str:
        raise RuntimeError("decoder crashed")


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_an_asr_failure_is_an_error_not_an_empty_reading(make_client) -> None:
    with make_client(_BrokenEngine()) as client:
        grant_voice_consent(client)
        res = analyse(client, utterance(1.2))
        assert res.status_code == 502, res.text
        assert res.json()["error"]["code"] == "ASR_FAILED"
        assert client.get(f"{API}/voice-profiles").json() == []


# --- sign-in and consent (ADR 0009) ----------------------------------------------------------


@pytest.mark.parametrize("decision", [None, "declined"])
def test_analysis_needs_consent_to_the_voice_profile_purpose(
    make_client, fake_engine, decision
) -> None:
    with make_client(fake_engine) as client:
        if decision:
            decide_voice_consent(client, voice_profile=decision, voice_model_training="declined")
        res = analyse(client, utterance(1.2))
        assert res.status_code == 403, res.text
        assert res.json()["error"]["code"] == "VOICE_CONSENT_REQUIRED"
        # the script is text only: it stays readable, so the choice can be made knowingly
        assert client.get(f"{API}/voice-enrollment/script").status_code == 200


def test_enrollment_needs_a_session(make_client, fake_engine) -> None:
    with make_client(fake_engine) as client:
        version = client.get(f"{API}/voice-enrollment/script").json()["version"]
        client.cookies.clear()
        assert client.get(f"{API}/voice-enrollment/script").status_code == 401
        res = client.post(
            f"{API}/voice-enrollment/analysis?script_version={version}",
            content=utterance(1.2),
            headers=HEADERS,
        )
        assert res.status_code == 401, res.text


# --- the UI takes its limits from the backend, never its own copy ---------------------------


def test_script_says_how_long_a_reading_may_be(client) -> None:
    from app.core.config import get_settings

    body = client.get(f"{API}/voice-enrollment/script").json()
    assert body["max_seconds"] == get_settings().enrollment_max_audio_seconds


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_a_matching_reading_is_learnable_and_another_text_is_not(client) -> None:
    assert analyse(client, utterance(1.2)).json()["learnable"] is True
    assert analyse(client, b"\x00\x00" * 16000 * 2).json()["learnable"] is False
