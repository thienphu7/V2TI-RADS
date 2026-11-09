"""PhoWhisper-large (vinai/PhoWhisper-large, CTranslate2 export) on GPU via faster-whisper."""

import asyncio
import gc
import glob
import os
import site
import sys
from typing import Any

from app.adapters.asr.biasing import whisper_prompt
from app.core.errors import ModelNotReadyError


def add_cuda_dll_dirs() -> None:
    """On Windows, expose the CUDA 12 / cuDNN 9 DLLs shipped in the nvidia-* wheels."""
    if sys.platform != "win32":
        return
    for base in site.getsitepackages():
        for d in glob.glob(os.path.join(base, "nvidia", "*", "bin")):
            os.add_dll_directory(d)
            if d not in os.environ["PATH"]:
                os.environ["PATH"] = d + os.pathsep + os.environ["PATH"]


class PhoWhisperAsrEngine:
    """Whisper decoding of one utterance at a time (RTF ~0.25 on a GTX 1650, int8)."""

    name = "phowhisper-large"

    def __init__(
        self,
        model_dir: str,
        device: str = "cuda",
        compute_type: str = "int8_float16",
        prompt: bool = True,
    ) -> None:
        """Point the engine at a CTranslate2 model folder (eval/asr/convert.py output).

        ``prompt`` gives Whisper the TI-RADS glossary and the previous line as its prompt
        (adapters/asr/biasing.py).
        """
        self._dir = model_dir
        self._device = device
        self._compute_type = compute_type
        self._prompt = prompt
        self._model: Any = None

    def load(self) -> None:
        """Load weights onto the GPU."""
        add_cuda_dll_dirs()
        from faster_whisper import WhisperModel  # optional dependency (extra "asr")

        self._model = WhisperModel(self._dir, device=self._device, compute_type=self._compute_type)

    def unload(self) -> None:
        """Free GPU memory."""
        self._model = None
        gc.collect()

    def decode(self, audio: bytes, context: str = "") -> str:
        """Transcribe 16 kHz mono PCM16 audio (blocking)."""
        import numpy as np

        if self._model is None:
            raise ModelNotReadyError("PhoWhisper is not loaded")
        samples = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0
        segments, _ = self._model.transcribe(
            samples,
            language="vi",
            task="transcribe",
            beam_size=5,
            condition_on_previous_text=False,
            vad_filter=False,
            without_timestamps=True,
            initial_prompt=whisper_prompt(context) if self._prompt else None,
        )
        return " ".join(s.text.strip() for s in segments).strip()

    async def transcribe(self, audio: bytes, sample_rate_hz: int, context: str = "") -> str:
        """Transcribe in a worker thread."""
        if sample_rate_hz != 16000:
            raise ValueError("PhoWhisper expects 16 kHz audio")
        return await asyncio.to_thread(self.decode, audio, context)
