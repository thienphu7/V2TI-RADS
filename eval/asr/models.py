"""Models in the ASR benchmark.

`source` is a faster-whisper model name, or a folder under <models-dir> produced by
convert.py (CTranslate2 format), or the Zipformer Hugging Face repo.
`compute_type` is chosen to fit a 4 GB GPU: large models are loaded as int8 weights.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    """One benchmark entry."""

    name: str
    backend: str  # "faster-whisper" | "zipformer"
    source: str
    params: str
    device: str = "cuda"
    compute_type: str = "float16"
    hf_repo: str = ""  # original weights, for convert.py
    hf_subfolder: str = ""


MODELS = [
    ModelSpec("whisper-tiny", "faster-whisper", "tiny", "39M"),
    ModelSpec("whisper-base", "faster-whisper", "base", "74M"),
    ModelSpec("whisper-small", "faster-whisper", "small", "244M"),
    ModelSpec("whisper-medium", "faster-whisper", "medium", "769M"),
    ModelSpec(
        "whisper-large-v2", "faster-whisper", "large-v2", "1.55B", compute_type="int8_float16"
    ),
    ModelSpec(
        "whisper-large-v3", "faster-whisper", "large-v3", "1.55B", compute_type="int8_float16"
    ),
    ModelSpec("whisper-large-v3-turbo", "faster-whisper", "large-v3-turbo", "809M"),
    ModelSpec(
        "phowhisper-tiny",
        "faster-whisper",
        "phowhisper-tiny",
        "39M",
        hf_repo="vinai/PhoWhisper-tiny",
    ),
    ModelSpec(
        "phowhisper-base",
        "faster-whisper",
        "phowhisper-base",
        "74M",
        hf_repo="vinai/PhoWhisper-base",
    ),
    ModelSpec(
        "phowhisper-small",
        "faster-whisper",
        "phowhisper-small",
        "244M",
        hf_repo="vinai/PhoWhisper-small",
    ),
    ModelSpec(
        "phowhisper-medium",
        "faster-whisper",
        "phowhisper-medium",
        "769M",
        hf_repo="vinai/PhoWhisper-medium",
    ),
    ModelSpec(
        "phowhisper-large",
        "faster-whisper",
        "phowhisper-large",
        "1.55B",
        compute_type="int8_float16",
        hf_repo="vinai/PhoWhisper-large",
    ),
    ModelSpec(
        "multimed-whisper-small-vi",
        "faster-whisper",
        "multimed-whisper-small-vi",
        "244M",
        hf_repo="leduckhai/MultiMed-ST",
        hf_subfolder="asr/whisper-small-vietnamese",
    ),
    ModelSpec(
        "zipformer-30m-rnnt",
        "zipformer",
        "hynt/Zipformer-30M-RNNT-6000h",
        "30M",
        device="cpu",
        compute_type="fp32",
    ),
]

BY_NAME = {m.name: m for m in MODELS}
