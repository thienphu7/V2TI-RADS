import struct
from pathlib import Path

from app.adapters.asr.biasing import (
    GLOSSARY_PROMPT,
    HOTWORDS,
    PREV_WORDS,
    whisper_prompt,
    write_bpe_vocab,
    write_hotwords,
)


def _msg(field: int, payload: bytes) -> bytes:
    return bytes([field << 3 | 2, len(payload)]) + payload


def _piece(text: str, score: float) -> bytes:
    body = _msg(1, text.encode("utf-8")) + bytes([2 << 3 | 5]) + struct.pack("<f", score)
    return _msg(1, body + bytes([3 << 3 | 0, 1]))  # type = NORMAL


def test_bpe_vocab_is_read_from_the_sentencepiece_model(tmp_path: Path) -> None:
    model = tmp_path / "bpe.model"
    trainer_spec = _msg(2, b"\x08\x01")  # another top-level field, skipped
    model.write_bytes(_piece("<unk>", 0.0) + _piece("▁THÙY", -3.5) + trainer_spec)
    vocab = write_bpe_vocab(model, tmp_path).read_text(encoding="utf-8")
    assert vocab == "<unk>\t0\n▁THÙY\t-3.5\n"


def test_hotwords_are_upper_case_vocabulary(tmp_path: Path) -> None:
    lines = write_hotwords(tmp_path).read_text(encoding="utf-8").splitlines()
    assert lines == [w.upper() for w in HOTWORDS]
    assert not any("KHÔNG" in w or any(c.isdigit() for c in w) for w in lines)


def test_whisper_prompt_is_the_glossary_and_the_tail_of_the_previous_line() -> None:
    assert whisper_prompt("") == GLOSSARY_PROMPT
    prev = " ".join(f"w{i}" for i in range(40))
    prompt = whisper_prompt(prev)
    assert prompt is not None and prompt.startswith(GLOSSARY_PROMPT)
    assert prompt.split()[-PREV_WORDS:] == prev.split()[-PREV_WORDS:]
    assert "w14" not in prompt.split()
