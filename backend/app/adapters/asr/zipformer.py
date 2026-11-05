"""Zipformer-30M RNN-T (hynt/Zipformer-30M-RNNT-6000h) on CPU via sherpa-onnx."""

import asyncio
from pathlib import Path
from typing import Any

from app.core.errors import ModelNotReadyError


def _find(model_dir: Path, prefix: str) -> Path:
    # prefer the fp32 export over int8 (the benchmark used fp32)
    files = sorted(model_dir.glob(f"{prefix}*.onnx"), key=lambda p: ("int8" in p.name, p.name))
    if not files:
        raise FileNotFoundError(f"No {prefix}*.onnx in {model_dir}")
    return files[0]


class ZipformerAsrEngine:
    """Offline transducer decoding of one utterance at a time (RTF ~0.03 on CPU)."""

    name = "zipformer-30m-rnnt"

    def __init__(self, model_dir: str, num_threads: int = 4) -> None:
        """Point the engine at the folder with encoder/decoder/joiner ONNX files."""
        self._dir = Path(model_dir)
        self._threads = num_threads
        self._recognizer: Any = None

    def load(self) -> None:
        """Create the recognizer."""
        import sherpa_onnx  # optional dependency (extra "asr")

        tokens = self._dir / "tokens.txt"
        if not tokens.exists():
            tokens = self._dir / "config.json"  # the HF repo ships tokens.txt under this name
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(_find(self._dir, "encoder")),
            decoder=str(_find(self._dir, "decoder")),
            joiner=str(_find(self._dir, "joiner")),
            tokens=str(tokens),
            num_threads=self._threads,
            sample_rate=16000,
            feature_dim=80,
            decoding_method="modified_beam_search",
            max_active_paths=4,
        )

    def unload(self) -> None:
        """Drop the recognizer."""
        self._recognizer = None

    def decode(self, audio: bytes) -> str:
        """Transcribe 16 kHz mono PCM16 audio (blocking)."""
        import numpy as np

        if self._recognizer is None:
            raise ModelNotReadyError("Zipformer is not loaded")
        samples = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0
        stream = self._recognizer.create_stream()
        stream.accept_waveform(16000, samples)
        self._recognizer.decode_stream(stream)
        return str(stream.result.text).strip().lower()

    async def transcribe(self, audio: bytes, sample_rate_hz: int) -> str:
        """Transcribe in a worker thread."""
        if sample_rate_hz != 16000:
            raise ValueError("Zipformer expects 16 kHz audio")
        return await asyncio.to_thread(self.decode, audio)
