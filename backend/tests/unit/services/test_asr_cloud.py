import httpx
import pytest

from app.adapters.asr.elevenlabs import ElevenLabsAsrEngine, Line, keyterms, sentences
from app.core.errors import AsrCloudError

PCM = b"\x01\x00" * 1600  # 0.1 s of 16 kHz PCM16


def word(text: str, start: float, end: float) -> dict:
    return {"text": text, "start": start, "end": end, "type": "word"}


def gap(start: float, end: float) -> dict:
    return {"text": " ", "start": start, "end": end, "type": "spacing"}


def answer(text: str, words: list[dict] | None = None) -> httpx.Response:
    return httpx.Response(200, json={"text": text, "words": words or []})


def engine(handler, key: str = "xi-test") -> ElevenLabsAsrEngine:
    eng = ElevenLabsAsrEngine(key, "scribe_v2_medical", 5, transport=httpx.MockTransport(handler))
    eng.RETRY_WAIT_S = 0
    return eng


def test_sentences_end_at_punctuation_and_keep_decimals() -> None:
    words = [
        word("Thùy", 1.0, 1.2), gap(1.2, 1.3), word("phải", 1.3, 1.5), gap(1.5, 1.6),
        word("3.7.", 1.6, 2.0), gap(2.0, 2.1), word("Nhu", 2.1, 2.3), gap(2.3, 2.4),
        word("mô", 2.4, 2.6),
    ]  # fmt: skip
    assert sentences(words, "") == [Line("Thùy phải 3.7.", 1.0, 2.0), Line("Nhu mô", 2.1, 2.6)]


def test_a_long_pause_ends_a_sentence() -> None:
    words = [word("bờ", 0.0, 0.2), gap(0.2, 2.0), word("đều", 2.0, 2.3)]
    assert sentences(words, "") == [Line("bờ", 0.0, 0.2), Line("đều", 2.0, 2.3)]


def test_without_words_the_text_is_split_by_punctuation() -> None:
    assert sentences([], "Thùy phải 3.7. Nhu mô đều") == [
        Line("Thùy phải 3.7.", 0.0, 0.0),
        Line("Nhu mô đều", 0.0, 0.0),
    ]


@pytest.mark.anyio
async def test_request_sends_wav_model_language_and_keyterms() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer("Thùy phải.", [word("Thùy", 0.0, 0.2), word("phải.", 0.3, 0.5)])

    lines = await engine(handler).transcribe_lines(PCM, 16000)
    assert lines == [Line("Thùy phải.", 0.0, 0.5)]
    req = seen[0]
    assert req.url == "https://api.elevenlabs.io/v1/speech-to-text"
    assert req.headers["xi-api-key"] == "xi-test"
    body = req.content
    assert b'name="model_id"\r\n\r\nscribe_v2_medical' in body
    assert b'name="language_code"\r\n\r\nvi' in body
    assert b'name="keyterms"' in body
    assert b"RIFF" in body and b"WAVE" in body


@pytest.mark.anyio
async def test_transcribe_returns_the_whole_text() -> None:
    out = await engine(lambda r: answer("  Thùy phải. Nhu mô đều  ")).transcribe(PCM, 16000)
    assert out == "Thùy phải. Nhu mô đều"


@pytest.mark.anyio
async def test_an_overloaded_api_is_tried_again() -> None:
    calls = iter([httpx.Response(503), answer("Thùy phải.")])
    lines = await engine(lambda r: next(calls)).transcribe_lines(PCM, 16000)
    assert [x.text for x in lines] == ["Thùy phải."]


@pytest.mark.anyio
async def test_repeated_failures_raise_without_the_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="overloaded xi-test")

    with pytest.raises(AsrCloudError) as err:
        await engine(handler).transcribe_lines(PCM, 16000)
    assert "xi-test" not in str(err.value)


@pytest.mark.anyio
async def test_a_refused_key_is_not_retried() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(401)

    with pytest.raises(AsrCloudError):
        await engine(handler).transcribe_lines(PCM, 16000)
    assert len(calls) == 1


def test_load_needs_a_key() -> None:
    with pytest.raises(ValueError):
        engine(lambda r: answer(""), key="").load()


@pytest.mark.anyio
async def test_empty_audio_makes_no_call() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no call expected")

    assert await engine(handler).transcribe_lines(b"", 16000) == []


@pytest.mark.anyio
async def test_the_terms_of_the_form_replace_the_thyroid_ones() -> None:
    bodies: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content.decode("utf-8", "ignore"))
        return answer("")

    await engine(handler).transcribe_lines(PCM, 16000)
    await engine(handler).transcribe_lines(PCM, 16000, ["thùy lưỡi", "nốt kính mờ"])
    assert bodies[0].count('name="keyterms"') == len(keyterms()) and "tirads" in bodies[0]
    assert bodies[1].count('name="keyterms"') == 2 and "thùy lưỡi" in bodies[1]


def test_keyterms_are_lower_case_longest_first_and_at_most_100() -> None:
    assert keyterms(["Nang", "bờ tua gai", "nang"]) == ["bờ tua gai", "nang"]
    assert len(keyterms([f"từ {i}" for i in range(150)])) == 100
