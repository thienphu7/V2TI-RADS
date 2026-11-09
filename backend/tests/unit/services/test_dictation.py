import array
import asyncio
import math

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

    async def transcribe(self, audio: bytes, sample_rate_hz: int, context: str = "") -> str:
        self.calls += 1
        self.contexts.append(context)
        return await super().transcribe(audio, sample_rate_hz)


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
