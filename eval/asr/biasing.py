"""Domain biasing for the ASR experiment: the app's own lists (backend/app/adapters/asr/biasing.py).

Imported from the backend so the benchmark measures exactly what the app runs. That module is
plain Python (no backend dependencies), so the benchmark venv can import it.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.adapters.asr.biasing import (
    GLOSSARY_PROMPT,
    HOTWORDS,
    HOTWORDS_SCORE,
    PREV_WORDS,
    write_bpe_vocab,
    write_hotwords,
)
from app.adapters.asr.biasing import whisper_prompt as _whisper_prompt

__all__ = [
    "GLOSSARY_PROMPT",
    "HOTWORDS",
    "HOTWORDS_SCORE",
    "PREV_WORDS",
    "write_bpe_vocab",
    "write_hotwords",
]


def whisper_prompt(variant: str, prev: str) -> str | None:
    """initial_prompt for a benchmark variant (base, glossary, prev, glossary_prev)."""
    return _whisper_prompt(prev, variant)
