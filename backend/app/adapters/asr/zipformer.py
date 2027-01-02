"""Fast engine: a Zipformer RNN-T transducer on CPU via sherpa-onnx.

The model is gipformer1.5-68M (g-group-ai-lab/gipformer1.5-68M-rnnt, MIT licence), chosen in
ADR 0010 over the earlier hynt/Zipformer-30M-RNNT-6000h (CC BY-NC-ND). Any sherpa-onnx
transducer folder with encoder/decoder/joiner .onnx files, tokens and bpe.model loads the same way.
"""

import asyncio
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.adapters.asr.biasing import HOTWORDS_SCORE, stream_hotwords, write_bpe_vocab
from app.core.errors import ModelNotReadyError


def _find(model_dir: Path, prefix: str) -> Path:
    # prefer the fp32 export over int8 (the benchmark used fp32)
    files = sorted(model_dir.glob(f"{prefix}*.onnx"), key=lambda p: ("int8" in p.name, p.name))
    if not files:
        raise FileNotFoundError(f"No {prefix}*.onnx in {model_dir}")
    return files[0]


class ZipformerAsrEngine:
    """Offline transducer decoding of one utterance at a time (RTF ~0.04 on CPU)."""

    name = "gipformer1.5-68m"

    def __init__(self, model_dir: str, num_threads: int = 4, hotwords: bool = True) -> None:
        """Point the engine at the folder with encoder/decoder/joiner ONNX files.

        ``hotwords`` biases the beam search toward the words of the form dictated, which come with
        each utterance (adapters/asr/biasing.py); it needs the model's bpe.model and is skipped
        without it.
        """
        self._dir = Path(model_dir)
        self._threads = num_threads
        self._hotwords = hotwords
        self._recognizer: Any = None
        self.hotwords_active = False

    def load(self) -> None:
        """Create the recognizer."""
        import sherpa_onnx  # optional dependency (extra "asr")

        tokens = self._dir / "tokens.txt"
        if not tokens.exists():
            tokens = self._dir / "config.json"  # the HF repo ships tokens.txt under this name
        biasing: dict[str, Any] = {}
        bpe_model = self._dir / "bpe.model"
        if self._hotwords and bpe_model.is_file():
            work = Path(tempfile.mkdtemp(prefix="v2r-hotwords-"))  # the model folder is read-only
            biasing = {
                "hotwords_score": HOTWORDS_SCORE,
                "modeling_unit": "bpe",
                "bpe_vocab": str(write_bpe_vocab(bpe_model, work)),
            }
        self.hotwords_active = bool(biasing)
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
            **biasing,
        )

    def unload(self) -> None:
        """Drop the recognizer."""
        self._recognizer = None

    def decode(self, audio: bytes, terms: Sequence[str] | None = None) -> str:
        """Transcribe 16 kHz mono PCM16 audio (blocking); ``terms``: see ``transcribe``."""
        import numpy as np

        if self._recognizer is None:
            raise ModelNotReadyError("Zipformer is not loaded")
        samples = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0
        stream = self._recognizer.create_stream(
            stream_hotwords(terms) if self.hotwords_active else None
        )
        stream.accept_waveform(16000, samples)
        self._recognizer.decode_stream(stream)
        return str(stream.result.text).strip().lower()

    async def transcribe(
        self,
        audio: bytes,
        sample_rate_hz: int,
        context: str = "",
        terms: Sequence[str] | None = None,
    ) -> str:
        """Transcribe in a worker thread; ``terms``: words to expect (None: the thyroid ones)."""
        if sample_rate_hz != 16000:
            raise ValueError("Zipformer expects 16 kHz audio")
        return await asyncio.to_thread(self.decode, audio, terms)
