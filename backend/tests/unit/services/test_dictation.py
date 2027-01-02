import array
import asyncio
import math
from collections.abc import Sequence

import pytest

from app.adapters.asr.fake import FakeAsrEngine
from app.services.dictation import BYTES_PER_S, DictationSession, VadConfig, frame_dbfs


def tone(seconds: float, amplitude: int = 6000) -> bytes:
    n = int(16000 * seconds)
    return array.array(
        "h", (int(amplitude * math.sin(2 * math.pi * 220 * i / 16000)) for i in range(n))
    ).tobytes()


def silence(seconds: float) -> bytes:
    return b"\x00\x00" * int(16000 * seconds)


def test_frame_level_of_silence_is_very_low() -> None:
    assert frame_dbfs(silence(0.02)) < -90
    assert frame_dbfs(tone(0.02)) > -20


def test_pauses_split_speech_into_final_segments_with_partials() -> None:
    async def scenario() -> tuple[list[str], list[str]]:
        finals: list[str] = []
        partials: list[str] = []
        engine = FakeAsrEngine("bờ đều")

        async def on_final(utt, text, started, ended):
            finals.append(text)
            assert (ended - started).total_seconds() > 0.5

        async def on_partial(utt, text):
            partials.append(text)

        async def on_error(code, message):
            raise AssertionError(message)

        session = DictationSession(
            lambda: engine, on_partial, on_final, on_error, partial_interval_s=0.5
        )
        audio = silence(0.5) + tone(1.6) + silence(1.0) + tone(1.0) + silence(1.0)
        for i in range(0, len(audio), BYTES_PER_S // 10):  # 100 ms chunks, like the browser
            await session.feed(audio[i : i + BYTES_PER_S // 10])
            await asyncio.sleep(0)
        await session.close()
        return finals, partials

    finals, partials = asyncio.run(scenario())
    assert finals == ["bờ đều", "bờ đều"]
    assert partials  # the 1.6 s utterance produced at least one partial


def test_short_noise_bursts_are_ignored() -> None:
    async def scenario() -> list[str]:
        finals: list[str] = []

        async def on_final(utt, text, started, ended):
            finals.append(text)

        async def noop(*_):
            return None

        session = DictationSession(lambda: FakeAsrEngine("x"), noop, on_final, noop)
        await session.feed(silence(0.5) + tone(0.1) + silence(1.0))
        await session.close()
        return finals

    assert asyncio.run(scenario()) == []


def test_flush_closes_an_open_utterance() -> None:
    async def scenario() -> list[str]:
        finals: list[str] = []

        async def on_final(utt, text, started, ended):
            finals.append(text)

        async def noop(*_):
            return None

        session = DictationSession(lambda: FakeAsrEngine("tirads 4"), noop, on_final, noop)
        await session.feed(silence(0.3) + tone(1.0))
        assert session.in_utterance
        await session.flush()
        await session.close()
        return finals

    assert asyncio.run(scenario()) == ["tirads 4"]


class CountingEngine(FakeAsrEngine):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.calls = 0
        self.contexts: list[str] = []
        self.terms: list[Sequence[str] | None] = []

    async def transcribe(
        self,
        audio: bytes,
        sample_rate_hz: int,
        context: str = "",
        terms: Sequence[str] | None = None,
    ) -> str:
        self.calls += 1
        self.terms.append(terms)
        self.contexts.append(context)
        return await super().transcribe(audio, sample_rate_hz)


def test_every_decoding_gets_the_words_of_the_form() -> None:
    async def scenario() -> list[Sequence[str] | None]:
        async def noop(*_):
            return None

        engine = CountingEngine("xơ gan")
        session = DictationSession(
            lambda: engine, noop, noop, noop, partial_interval_s=0.5, keyterms=["xơ gan"]
        )
        for _ in range(2):  # long enough for partial texts
            await session.feed(tone(2.0) + silence(1.0))
        await session.close()
        return engine.terms

    terms = asyncio.run(scenario())
    assert len(terms) >= 2 and all(t == ["xơ gan"] for t in terms)


def run_with_check(check) -> tuple[list[str], list[str], int, int]:
    """Two utterances (one long enough for partials) through a session with a speech check."""

    async def scenario():
        finals: list[str] = []
        partials: list[str] = []
        checks = 0
        engine = CountingEngine("đây")

        def counted(audio: bytes) -> bool:
            nonlocal checks
            checks += 1
            return check(audio)

        async def on_final(utt, text, started, ended):
            finals.append(text)

        async def on_partial(utt, text):
            partials.append(text)

        async def noop(*_):
            return None

        session = DictationSession(
            lambda: engine, on_partial, on_final, noop, partial_interval_s=0.5, has_speech=counted
        )
        audio = silence(0.5) + tone(2.0) + silence(1.0) + tone(1.0) + silence(1.0)
        for i in range(0, len(audio), BYTES_PER_S // 10):
            await session.feed(audio[i : i + BYTES_PER_S // 10])
            await asyncio.sleep(0)
        await session.close()
        return finals, partials, engine.calls, checks

    return asyncio.run(scenario())


def test_audio_without_speech_never_reaches_the_engine() -> None:
    finals, partials, calls, checks = run_with_check(lambda audio: False)
    assert finals == [] and partials == [] and calls == 0
    assert checks >= 2  # both utterances were checked


def test_speech_is_checked_once_per_utterance() -> None:
    finals, partials, _, checks = run_with_check(lambda audio: True)
    assert finals == ["đây", "đây"] and partials
    assert checks == 2


def test_a_failing_speech_check_lets_audio_through() -> None:
    def broken(audio: bytes) -> bool:
        raise RuntimeError("no model")

    finals, _, _, _ = run_with_check(broken)
    assert finals == ["đây", "đây"]


def loud_is_speech(frame: bytes) -> float:
    """Stands in for SileroStream: tones are 'speech', silence is not."""
    return 0.9 if frame_dbfs(frame) > -30 else 0.05


def test_silero_detector_cuts_on_speech_probability() -> None:
    async def scenario() -> list[str]:
        finals: list[str] = []

        async def on_final(utt, text, started, ended):
            finals.append(text)

        async def noop(*_):
            return None

        session = DictationSession(
            lambda: FakeAsrEngine("bờ đều"),
            noop,
            on_final,
            noop,
            vad=VadConfig(detector="silero", end_silence_ms=1000),
            speech_prob=loud_is_speech,
        )
        # a 0.8 s pause no longer ends the line; the 1.2 s one does
        await session.feed(
            silence(0.5) + tone(1.0) + silence(0.8) + tone(1.0) + silence(1.2) + tone(1.0)
        )
        await session.close()
        return finals

    assert asyncio.run(scenario()) == ["bờ đều", "bờ đều"]


def test_silero_detector_needs_a_probability_stream() -> None:
    async def scenario() -> None:
        async def noop(*_):
            return None

        DictationSession(
            lambda: FakeAsrEngine("x"), noop, noop, noop, vad=VadConfig(detector="silero")
        )

    with pytest.raises(ValueError):
        asyncio.run(scenario())


def test_each_utterance_gets_the_previous_final_as_context() -> None:
    async def scenario() -> list[str]:
        engine = CountingEngine("thùy phải")

        async def noop(*_):
            return None

        session = DictationSession(lambda: engine, noop, noop, noop, partial_interval_s=60)
        audio = silence(0.5) + tone(1.0) + silence(1.0) + tone(1.0) + silence(1.0)
        for i in range(0, len(audio), BYTES_PER_S // 10):
            await session.feed(audio[i : i + BYTES_PER_S // 10])
            await asyncio.sleep(0)
        await session.close()
        return engine.contexts

    assert asyncio.run(scenario()) == ["", "thùy phải"]


class FakeCloudEngine:
    """Cloud-style engine: whole-pass transcription with sentence times."""

    name = "fake-cloud"
    is_cloud = True

    def __init__(self, lines=None, fail: bool = False) -> None:
        from app.adapters.asr.elevenlabs import Line

        self.lines = (
            lines
            if lines is not None
            else [Line("Thùy phải.", 0.5, 1.5), Line("Bờ đều.", 2.0, 3.0)]
        )
        self.fail = fail
        self.calls: list[int] = []

    async def transcribe_lines(self, audio: bytes, sample_rate_hz: int, terms=None):
        from app.core.errors import AsrCloudError

        self.calls.append(len(audio))
        if self.fail:
            raise AsrCloudError("down")
        return self.lines


def pass_session(engine, finals, errors, states, fallback=None):
    from datetime import UTC, datetime

    from app.services.dictation import PassSession

    async def on_final(utt, text, started, ended):
        finals.append((utt, text, started, ended))

    async def on_error(code, message):
        errors.append(code)

    async def on_state(state):
        states.append(state)

    t0 = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
    session = PassSession(lambda: engine, on_final, on_error, on_state, fallback, clock=lambda: t0)
    return session, t0


def test_a_pass_is_transcribed_once_at_stop_with_line_times() -> None:
    async def scenario() -> None:
        finals, errors, states = [], [], []
        engine = FakeCloudEngine()
        session, t0 = pass_session(engine, finals, errors, states)
        for _ in range(10):
            await session.feed(tone(0.3))
        assert engine.calls == []  # nothing is sent while the physician dictates
        await session.flush()
        assert engine.calls == [len(tone(0.3)) * 10]
        assert states == ["transcribing"]
        assert [f[1] for f in finals] == ["Thùy phải.", "Bờ đều."]
        assert [f[0] for f in finals] == [1, 2]
        assert (finals[0][2] - t0).total_seconds() == 0.5
        assert (finals[1][3] - t0).total_seconds() == 3.0
        assert errors == []
        await session.flush()  # the buffer is empty again: no second call
        assert len(engine.calls) == 1

    asyncio.run(scenario())


def test_a_second_pass_starts_after_the_first_ones_audio() -> None:
    async def scenario() -> None:
        finals, errors, states = [], [], []
        session, t0 = pass_session(FakeCloudEngine(), finals, errors, states)
        await session.feed(silence(4.0))
        await session.flush()
        await session.feed(silence(1.0))
        await session.close()
        assert (finals[2][2] - t0).total_seconds() == 4.5
        assert [f[0] for f in finals] == [1, 2, 3, 4]

    asyncio.run(scenario())


def test_an_empty_pass_makes_no_call() -> None:
    async def scenario() -> None:
        finals, errors, states = [], [], []
        engine = FakeCloudEngine()
        session, _ = pass_session(engine, finals, errors, states)
        await session.close()
        assert engine.calls == [] and finals == [] and errors == [] and states == []

    asyncio.run(scenario())


def test_close_without_stop_still_transcribes() -> None:
    async def scenario() -> None:
        finals, errors, states = [], [], []
        session, _ = pass_session(FakeCloudEngine(), finals, errors, states)
        await session.feed(tone(1.0))
        await session.close()
        assert len(finals) == 2

    asyncio.run(scenario())


def test_a_failed_api_falls_back_to_the_local_engine() -> None:
    async def scenario() -> None:
        finals, errors, states = [], [], []
        replayed: list[int] = []

        async def fallback(pcm: bytes, start: int) -> None:
            replayed.append(len(pcm))

        session, _ = pass_session(FakeCloudEngine(fail=True), finals, errors, states, fallback)
        await session.feed(tone(1.0))
        await session.flush()
        assert replayed == [len(tone(1.0))]
        assert finals == [] and errors == []
        assert states == ["transcribing", "fallback"]

    asyncio.run(scenario())


def test_a_failed_api_without_fallback_reports_the_error() -> None:
    async def scenario() -> None:
        finals, errors, states = [], [], []
        session, _ = pass_session(FakeCloudEngine(fail=True), finals, errors, states)
        await session.feed(tone(1.0))
        await session.flush()
        assert errors == ["ASR_CLOUD_FAILED"] and finals == []

    asyncio.run(scenario())


def test_a_pass_decoded_locally_keeps_its_place_in_the_dictation() -> None:
    """Its lines are timed from the pass's own start, not from the moment of the fallback."""

    async def scenario() -> list[int]:
        starts: list[int] = []

        async def fallback(pcm: bytes, start: int) -> None:
            starts.append(start)

        session, _ = pass_session(FakeCloudEngine(fail=True), [], [], [], fallback)
        await session.feed(tone(1.0))
        await session.flush()
        await session.feed(tone(0.5))
        await session.close()
        return starts

    assert asyncio.run(scenario()) == [0, BYTES_PER_S]


def test_a_line_being_stored_is_finished_when_the_session_is_abandoned() -> None:
    async def scenario() -> list[str]:
        stored: list[str] = []
        storing = asyncio.Event()

        async def on_final(utt, text, started, ended):
            storing.set()
            await asyncio.sleep(0.02)
            stored.append(text)

        async def noop(*_):
            return None

        session = DictationSession(lambda: FakeAsrEngine("bờ đều"), noop, on_final, noop)
        await session.feed(tone(1.0) + silence(1.0) + tone(1.0) + silence(1.0))
        await storing.wait()
        await session.abandon()
        await session.close()  # nothing left to do, and it returns
        return stored

    assert asyncio.run(scenario()) == ["bờ đều"]  # the second one is for the next session
