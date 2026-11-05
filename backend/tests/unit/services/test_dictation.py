import array
import asyncio
import math

from app.adapters.asr.fake import FakeAsrEngine
from app.services.dictation import BYTES_PER_S, DictationSession, frame_dbfs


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
