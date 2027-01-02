"""The fast engine with a stand-in for sherpa-onnx: what it is told to expect."""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.adapters.asr.biasing import HOTWORDS
from app.adapters.asr.zipformer import ZipformerAsrEngine


class Recognizer:
    """Keeps what it was made with, and the words of every utterance."""

    def __init__(self, **made_with: Any) -> None:
        self.made_with = made_with
        self.hotwords: list[str | None] = []

    def create_stream(self, hotwords: str | None = None) -> Any:
        self.hotwords.append(hotwords)
        return SimpleNamespace(
            accept_waveform=lambda rate, samples: None, result=SimpleNamespace(text=" GAN ")
        )

    def decode_stream(self, stream: Any) -> None:
        return None


class Samples:
    """Stands in for a numpy array: the audio itself does not matter here."""

    def astype(self, kind: Any) -> "Samples":
        return self

    def __truediv__(self, by: float) -> "Samples":
        return self


@pytest.fixture
def loaded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """``loaded(biasing, bpe)``: an engine that has loaded its model, and the recognizer."""
    made = SimpleNamespace(OfflineRecognizer=SimpleNamespace(from_transducer=Recognizer))
    monkeypatch.setitem(sys.modules, "sherpa_onnx", made)
    numpy = SimpleNamespace(frombuffer=lambda *a, **k: Samples(), int16=None, float32=None)
    monkeypatch.setitem(sys.modules, "numpy", numpy)  # both come with the extra "asr"

    def load(biasing: bool = True, bpe: bool = True) -> tuple[ZipformerAsrEngine, Recognizer]:
        for name in ("encoder.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt"):
            (tmp_path / name).touch()
        if bpe:
            (tmp_path / "bpe.model").touch()
        engine = ZipformerAsrEngine(str(tmp_path), hotwords=biasing)
        engine.load()
        return engine, engine._recognizer

    return load


def test_the_words_go_with_each_utterance(loaded: Any) -> None:
    engine, recognizer = loaded()
    # a list given at loading would be added to the words of every form
    assert "hotwords_file" not in recognizer.made_with
    for terms in (["xơ gan", "thải thuốc"], ["nốt kính mờ"]):
        assert asyncio.run(engine.transcribe(b"\0\0", 16000, terms=terms)) == "gan"
    assert recognizer.hotwords == ["XƠ GAN/THẢI THUỐC", "NỐT KÍNH MỜ"]


def test_without_words_of_a_form_it_expects_the_thyroid_ones(loaded: Any) -> None:
    engine, recognizer = loaded()
    asyncio.run(engine.transcribe(b"\0\0", 16000))
    assert recognizer.hotwords == ["/".join(w.upper() for w in HOTWORDS)]


@pytest.mark.parametrize("off", [{"biasing": False}, {"bpe": False}])
def test_with_biasing_off_no_word_is_expected(loaded: Any, off: dict[str, bool]) -> None:
    engine, recognizer = loaded(**off)
    asyncio.run(engine.transcribe(b"\0\0", 16000, terms=["xơ gan"]))
    assert recognizer.hotwords == [None]
    assert "bpe_vocab" not in recognizer.made_with and not engine.hotwords_active


def test_a_slash_in_a_phrase_does_not_cut_it_in_two(loaded: Any) -> None:
    engine, recognizer = loaded()
    asyncio.run(engine.transcribe(b"\0\0", 16000, terms=["t2/flair", "  "]))
    assert recognizer.hotwords == ["T2 FLAIR"]
