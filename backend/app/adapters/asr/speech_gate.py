"""Silero VAD check that an utterance holds speech before it is decoded.

The dictation VAD is energy based: a breath, a mouse click or a noisy stretch opens an
utterance as readily as a word. Given such audio, both engines invent text: PhoWhisper whole
sentences ("đây là một trong những trường hợp quan trọng nhất ..."), Zipformer a word or two
("đây", "không có"). Silero is a small speech/non-speech classifier (CPU, ~1 MB) that ships
with faster-whisper.

On the benchmark's 278 app-cut utterances (eval/results/2026-11-08-asr-biasing.md) every
real utterance holds at least 448 ms of speech by Silero's measure, while noise the energy VAD
let through (up to 10.9 s long) and synthetic silence or white noise hold 0 ms.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)


class SileroSpeechGate:
    """``has_speech(pcm16)`` is True when the audio holds at least ``min_speech_ms`` of speech."""

    def __init__(self, min_speech_ms: int = 250, threshold: float = 0.5) -> None:
        """Set the thresholds; the model loads on first use."""
        self._min_ms = min_speech_ms
        self._threshold = threshold
        self._vad: Any = None

    def load(self) -> None:
        """Load the Silero model (needs faster-whisper, extra "asr")."""
        from faster_whisper.vad import VadOptions, get_speech_timestamps, get_vad_model

        get_vad_model()  # cached by faster-whisper
        options = VadOptions(
            threshold=self._threshold, min_silence_duration_ms=100, speech_pad_ms=0
        )
        self._vad = lambda samples: get_speech_timestamps(samples, options)

    def speech_ms(self, audio: bytes) -> float:
        """Milliseconds of speech in 16 kHz mono PCM16 audio (blocking)."""
        import numpy as np

        if self._vad is None:
            self.load()
        samples = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0
        return float(sum(t["end"] - t["start"] for t in self._vad(samples)) / 16)

    def has_speech(self, audio: bytes) -> bool:
        """Whether the audio is worth decoding (blocking)."""
        ms = self.speech_ms(audio)
        if ms < self._min_ms:
            logger.info("Dropped %.1f s of audio without speech (%.0f ms)", len(audio) / 32000, ms)
            return False
        return True


class SileroStream:
    """Streaming Silero speech probability for one microphone stream.

    ``__call__(frame)`` takes PCM16 frames of any length and returns the probability of the
    latest complete 32 ms window. The model is recurrent: its state is carried from window to
    window, which gives exactly the probabilities of a whole-file pass.
    """

    WINDOW = 512  # samples (32 ms)
    CONTEXT = 64

    def __init__(self) -> None:
        """Load the shared model (faster-whisper caches it) and start with an empty state."""
        import numpy as np
        from faster_whisper.vad import get_vad_model

        self._np = np
        self._session = get_vad_model().session
        self._state = np.zeros((1, 1, 128), dtype=np.float32)
        self._cell = np.zeros((1, 1, 128), dtype=np.float32)
        self._context = np.zeros(self.CONTEXT, dtype=np.float32)
        self._buf = np.zeros(0, dtype=np.float32)
        self._prob = 0.0

    def __call__(self, frame: bytes) -> float:
        """Feed audio; return the latest window's speech probability."""
        np = self._np
        samples = np.frombuffer(frame, dtype=np.int16).astype(np.float32) / 32768.0
        self._buf = np.concatenate([self._buf, samples])
        while len(self._buf) >= self.WINDOW:
            window, self._buf = self._buf[: self.WINDOW], self._buf[self.WINDOW :]
            x = np.concatenate([self._context, window])[None]
            prob, self._state, self._cell = self._session.run(
                None, {"input": x, "h": self._state, "c": self._cell}
            )
            self._prob = float(np.asarray(prob).reshape(-1)[0])
            self._context = window[-self.CONTEXT :]
        return self._prob
