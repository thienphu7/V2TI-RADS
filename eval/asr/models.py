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
    # "faster-whisper" | "zipformer" | "sherpa-transducer" | "onnx-asr" | "chunkformer"
    # | "qwen3-asr" | "moss" | "api" (cloud API, run by eval/e2e/asr_api.py, not by run.py)
    backend: str
    source: str
    params: str
    device: str = "cuda"
    compute_type: str = "float16"
    hf_repo: str = ""  # original weights, for convert.py
    hf_subfolder: str = ""
    round: int = 1
    venv: str = ""  # "torch": run with the CUDA torch venv (<bench>/.venv-torch), see README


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

# Round 2 (eval/results/2026-11-15-asr-benchmark-round2.md). `source` is a folder under
# <models-dir> written by download.py, which pins the revision in a REVISION file.
MODELS += [
    # sherpa-onnx transducers on CPU, decoded like the round-1 Zipformer
    ModelSpec("vietasr-zipformer-68m", "sherpa-transducer", "vietasr-zipformer-68m", "68M",
              device="cpu", compute_type="fp32", round=2),
    ModelSpec("vietasr-zipformer-68m-int8", "sherpa-transducer", "vietasr-zipformer-68m-int8",
              "68M", device="cpu", compute_type="int8", round=2),
    ModelSpec("gipformer1.5-68m", "sherpa-transducer", "gipformer1.5-68m", "68M",
              device="cpu", compute_type="fp32", round=2),
    ModelSpec("gipformer1.5-68m-int8", "sherpa-transducer", "gipformer1.5-68m", "68M",
              device="cpu", compute_type="int8", round=2),
    ModelSpec("zipformer-150m", "sherpa-transducer", "zipformer-150m", "153M",
              device="cpu", compute_type="fp32", round=2),
    ModelSpec("zipformer-150m-int8", "sherpa-transducer", "zipformer-150m", "153M",
              device="cpu", compute_type="int8", round=2),
    # FastConformer CTC on CPU through onnx-asr (community ONNX export of the gated NeMo model).
    # The export drops digits and some accented letters; the fp32 export does the same.
    ModelSpec("parakeet-ctc-0.6b-vi", "onnx-asr", "parakeet-ctc-0.6b-vi", "600M",
              device="cpu", compute_type="int8", round=2),
    # Whisper fine-tunes through faster-whisper, as in round 1
    ModelSpec("erax-wow-turbo", "faster-whisper", "erax-wow-turbo", "809M",
              compute_type="int8_float16", round=2),
    ModelSpec("phoasr-whisper-small", "faster-whisper", "phoasr-whisper-small", "244M",
              hf_repo="Qualcomm-AI-Research/PhoASR-whisper-small", round=2),
    # PyTorch models (CUDA torch venv). MOSS was trained in bf16 and overflows in fp16 (it
    # writes only "!!!"); the GTX 1650 has no bf16 units, so bf16 runs emulated and slower.
    ModelSpec("chunkformer-rnnt-large", "chunkformer", "chunkformer-rnnt-large", "113M",
              compute_type="float32", round=2, venv="torch"),
    ModelSpec("qwen3-asr-0.6b", "qwen3-asr", "qwen3-asr-0.6b", "0.9B",
              compute_type="float16", round=2, venv="torch"),
    ModelSpec("moss-vi-6000h", "moss", "moss-vi-6000h", "0.9B",
              compute_type="bfloat16", round=2, venv="torch"),
    ModelSpec("moss-base", "moss", "moss-base", "0.9B",
              compute_type="bfloat16", round=2, venv="torch"),
]  # fmt: skip

# Added after round 2 (eval/results/2026-12-02-asr-vietnote.md): the offline exports of a
# streaming model; the app decodes whole utterances, so the offline export is the fair one.
MODELS += [
    ModelSpec("vietnote-zipformer-78m", "sherpa-transducer", "vietnote-zipformer-78m/offline/fp32",
              "78M", device="cpu", compute_type="fp32", round=3),
    ModelSpec("vietnote-zipformer-78m-int8", "sherpa-transducer",
              "vietnote-zipformer-78m/offline/int8", "78M", device="cpu", compute_type="int8",
              round=3),
    # cloud ASR APIs (KPI benchmark 2026-12-08): eval/e2e/asr_api.py, whole recording per call
    *(
        ModelSpec(name, "api", name.split("_", 1)[1], "API", device="api", round=3)
        for name in (
            "groq_whisper-large-v3",
            "groq_whisper-large-v3-turbo",
            "elevenlabs_scribe_v2",
            "elevenlabs_scribe_v2_medical",
            "elevenlabs_scribe_v3",
            "deepgram_nova-3",
            "gemini_gemini-3.1-flash-lite",
            "gemini_gemini-3.8-flash",
            "gemini_gemini-omni-1.2-flash",
        )
    ),
]  # fmt: skip

BY_NAME = {m.name: m for m in MODELS}
