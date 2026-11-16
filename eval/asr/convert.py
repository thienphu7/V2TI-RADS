"""Convert Hugging Face Whisper checkpoints (PhoWhisper, MultiMed) to CTranslate2.

Usage:
  python eval/asr/convert.py --models-dir <dir> [--only phowhisper-large ...]
"""

import argparse
import shutil
from pathlib import Path

from ctranslate2.converters import TransformersConverter
from huggingface_hub import snapshot_download
from models import MODELS

TOKENIZER_FILES = [
    "added_tokens.json", "merges.txt", "normalizer.json", "preprocessor_config.json",
    "special_tokens_map.json", "tokenizer_config.json", "vocab.json", "tokenizer.json",
]  # fmt: skip


def fetch(repo: str, subfolder: str, tmp: Path) -> Path:
    """Download weights + tokenizer into one flat folder."""
    if not subfolder:
        return Path(snapshot_download(repo, ignore_patterns=["*.md", ".gitattributes"]))
    # MultiMed keeps weights in <subfolder>/checkpoint-5000 and the tokenizer one level up
    snap = Path(
        snapshot_download(
            repo,
            allow_patterns=[
                f"{subfolder}/*.json",
                f"{subfolder}/merges.txt",
                f"{subfolder}/checkpoint-5000/config.json",
                f"{subfolder}/checkpoint-5000/generation_config.json",
                f"{subfolder}/checkpoint-5000/model.safetensors",
            ],
        )
    )
    flat = tmp / repo.replace("/", "--")
    flat.mkdir(parents=True, exist_ok=True)
    for f in (snap / subfolder).glob("*"):
        if f.is_file():
            shutil.copy(f, flat / f.name)
    for f in (snap / subfolder / "checkpoint-5000").glob("*"):
        shutil.copy(f, flat / f.name)
    return flat


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models-dir", required=True)
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    root = Path(a.models_dir)
    for m in MODELS:
        if not m.hf_repo or (a.only and m.name not in a.only):
            continue
        out = root / m.source
        if (out / "model.bin").exists():
            print(f"{m.name}: already converted")
            continue
        pinned = root / f"{m.source}-hf"  # round 2: download.py fetched a pinned revision
        src = pinned if pinned.is_dir() else fetch(m.hf_repo, m.hf_subfolder, root / "_tmp")
        copy = [f for f in TOKENIZER_FILES if (src / f).exists()]
        print(f"{m.name}: converting {src} -> {out}")
        # weights stored as float16; int8 for large models is applied at load time
        TransformersConverter(str(src), copy_files=copy).convert(str(out), quantization="float16")
    shutil.rmtree(root / "_tmp", ignore_errors=True)


if __name__ == "__main__":
    main()
