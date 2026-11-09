import array
import random

import pytest

from app.adapters.asr.speech_gate import SileroSpeechGate, SileroStream
from app.core.config import Settings
from app.services.asr_engines import build_dictation_vad

pytest.importorskip("faster_whisper")


def white_noise(seconds: float, level: float) -> bytes:
    rng = random.Random(0)
    n = int(16000 * seconds)
    return array.array("h", (int(rng.gauss(0, level) * 32767) for _ in range(n))).tobytes()


@pytest.mark.parametrize("level", [0.0, 0.0032, 0.01, 0.05])
def test_silence_and_noise_hold_no_speech(level: float) -> None:
    gate = SileroSpeechGate()
    assert gate.speech_ms(white_noise(2.0, level)) == 0
    assert not gate.has_speech(white_noise(2.0, level))


@pytest.mark.parametrize("level", [0.0, 0.01, 0.05])
def test_streaming_probability_stays_low_on_noise(level: float) -> None:
    stream = SileroStream()
    audio = white_noise(2.0, level)
    probs = [stream(audio[i : i + 640]) for i in range(0, len(audio), 640)]  # 20 ms frames
    assert max(probs) < 0.5


def test_dictation_vad_follows_the_setting() -> None:
    silero = build_dictation_vad(Settings(asr_vad="silero"))
    assert silero.config.detector == "silero" and silero.config.end_silence_ms == 1000
    assert silero.speech_prob is not None and silero.has_speech is None
    energy = build_dictation_vad(Settings(asr_vad="energy"))
    assert energy.config.detector == "energy" and energy.speech_prob is None
    assert energy.has_speech is not None  # the speech check guards the energy VAD
    assert build_dictation_vad(Settings(asr_vad="energy", asr_min_speech_ms=0)).has_speech is None
