"""Download the round-2 candidate models, pinned to a revision, one folder per model.

Usage:
  python eval/asr/download.py --models-dir <bench>/models [--only moss-vi-6000h ...]

Each model goes to <models-dir>/<name>/ with a REVISION file holding the repo and commit.
Only the files the benchmark loads are fetched (no demo videos, test zips or training
checkpoints). Round-1 models are fetched by convert.py / faster-whisper as before.
"""

import argparse
from pathlib import Path

from huggingface_hub import snapshot_download

# name -> (repo, commit, allow_patterns)
DOWNLOADS: dict[str, tuple[str, str, list[str]]] = {
    "moss-vi-6000h": (
        "hynt/MOSS-Transcribe-Diarize-Vietnamese-6000h",
        "d930a0b2d78f47abed5943d240c859c320454828",
        ["*.json", "*.py", "*.jinja", "*.txt", "model.safetensors", "LICENSE"],
    ),
    "moss-base": (
        "OpenMOSS-Team/MOSS-Transcribe-Diarize",
        "10304d926740cf5a5cee05a268086e3265197910",
        ["*.json", "*.py", "*.jinja", "*.txt", "*.safetensors"],
    ),
    "vietasr-zipformer-68m": (
        "csukuangfj/sherpa-onnx-zipformer-vi-2025-04-20",
        "0fc3fea3ccd9c50b439755fa8a6aba546cb3a7d4",
        ["*.onnx", "tokens.txt", "bpe.model", "README.md"],
    ),
    "vietasr-zipformer-68m-int8": (
        "csukuangfj/sherpa-onnx-zipformer-vi-int8-2025-04-20",
        "b2745a435379992ad3f299635468db0c34918e1e",
        ["*.onnx", "tokens.txt", "bpe.model", "README.md"],
    ),
    "gipformer1.5-68m": (
        "g-group-ai-lab/gipformer1.5-68M-rnnt",
        "dd9227dcd8705c13f33bdbe59728d546ab94480f",
        ["*.onnx", "tokens.txt", "bpe.model", "config.json", "README.md"],
    ),
    "zipformer-150m": (
        "hynt/ZipFormer-150M-CR-CTC-RNNT-6000h",
        "8c3d474d3d74cb247f4b8c7b0f8b48598ac8c1c6",
        ["*.onnx", "config.json", "bpe.model", "README.md"],
    ),
    "chunkformer-rnnt-large": (
        "khanhld/chunkformer-rnnt-large-vie",
        "9863592e00d6c02634c4ce2db8a4f3414f1ba7d6",
        ["*"],
    ),
    # the Transformers-native export: the qwen-asr package pins transformers 4.57, which
    # cannot share a venv with MOSS (transformers 5.22)
    "qwen3-asr-0.6b": (
        "Qwen/Qwen3-ASR-0.6B-hf",
        "7f1569a48a89f3e3f4dc3a5c9d28bddd903bc76c",
        ["*"],
    ),
    "erax-wow-turbo": (
        "erax-ai/EraX-WoW-Turbo-V1.1-CT2",
        "5f12f31eaa71aae0bdcaa6c71feb699c7a08e899",
        ["*"],
    ),
    "parakeet-ctc-0.6b-vi": (
        "OpenVoiceOS/nvidia-parakeet-ctc-0.6b-vietnamese-onnx",
        "ed9f55ba980eb1c9eeba02a5733eba7cba02f6e7",
        ["model.int8.onnx", "config.json", "vocab.txt", "README.md"],
    ),
    "phoasr-whisper-small-hf": (
        "Qualcomm-AI-Research/PhoASR-whisper-small",
        "da2d9ae0ac0a6a6faba20add61c2e980ccd85037",
        ["*.json", "*.txt", "*.safetensors", "README.md"],
    ),
    # CC BY-NC-SA 4.0 from this revision on (Apache-2.0 before 2026-11-25); offline exports only
    "vietnote-zipformer-78m": (
        "Kaisye/VietNote-Zipformer-78M-Streaming",
        "8227a1ce93f0412360b6994cdcc8c323a4f5ff19",
        ["offline/*", "tokens.txt", "bpe.model", "README.md", "LICENSE", "NOTICE"],
    ),
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models-dir", required=True)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    root = Path(a.models_dir)
    for name, (repo, rev, patterns) in DOWNLOADS.items():
        if a.only and name not in a.only:
            continue
        dest = root / name
        print(f"{name}: {repo}@{rev[:10]}", flush=True)
        snapshot_download(repo, revision=rev, local_dir=dest, allow_patterns=patterns)
        (dest / "REVISION").write_text(f"{repo}\n{rev}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
