"""Domain biasing for the local ASR engines: a Whisper prompt and Zipformer hotwords.

Measured on the benchmark, cut the way the app cuts (eval/results/2026-11-08-asr-biasing.md):
PhoWhisper with the glossary and the previous line lowers WER from 19.5% to 13.7%. Zipformer
with hotwords at score 1.5 lowers it from 16.6% to 14.2% (term errors from 27.2% to 21.7%).
The fast engine's current model, gipformer1.5-68M, was re-tuned (scores 0.5-4): at score 2,
WER goes from 13.4% to 11.2% and term errors from 24.4% to 19.1%, with numbers and TI-RADS
values level (eval/results/2026-11-15-asr-benchmark-round2.md). From 2.5 up, TI-RADS values
and numbers start to slip. The benchmark imports these lists, so what is measured is what runs.
"nang" and "sát eo" were added after a bug-or-gap check of gipformer's term errors
(2026-11-19, 38 held-out recordings, in-sample): "nang" heard right 12 -> 18 of 22, "sát eo"
4 -> 7 of 13, term errors 19.1% -> 18.5%, numbers, TI-RADS values, extra terms and noise level.

Both lists hold vocabulary only: no numbers and no negated phrases ("không có vi vôi hóa"),
so a biased model cannot copy a finding the physician did not dictate.
"""

import struct
from collections.abc import Iterator, Sequence
from pathlib import Path

# Read by Whisper as if it were the text just before the audio. It shifts the decoder's
# word choice and spelling toward these terms; it is not a list the output must come from.
GLOSSARY_PROMPT = (
    "Siêu âm tuyến giáp. Thùy phải, thùy trái, eo tuyến, nhu mô tuyến giáp. "
    "Nhân đặc, nhân hỗn hợp, nang, dạng bọt biển, chủ yếu tổ chức đặc. "
    "Giảm âm, rất giảm âm, đồng âm, tăng âm, trống âm. "
    "Bờ đều, bờ đa cung, bờ tua gai, giới hạn rõ. "
    "Trục song song, trục vuông góc với bề mặt da. "
    "Vi vôi hóa, vôi hóa thô, vôi hóa viền, đuôi sao chổi. "
    "TI-RADS. Hạch cổ, rốn hạch, nhóm sáu. Tưới máu, Doppler."
)

# Phrases the Zipformer beam search gets a bonus for while it is spelling them out.
HOTWORDS = [
    "thùy phải", "thùy trái", "eo tuyến", "nhu mô",
    "nhân đặc", "hỗn hợp", "bọt biển", "tổ chức đặc", "nang", "sát eo",
    "giảm âm", "rất giảm âm", "đồng âm", "tăng âm", "trống âm",
    "bờ đều", "đa cung", "tua gai", "giới hạn rõ",
    "trục song song", "vuông góc", "bề mặt da",
    "vi vôi hóa", "vôi hóa thô", "vôi hóa viền", "đuôi sao chổi",
    "tirads", "hạch cổ", "rốn hạch", "tưới máu",
]  # fmt: skip
HOTWORDS_SCORE = 2.0  # tuned on gipformer1.5-68M; Zipformer-30M was tuned at 1.5

# Whisper keeps at most 223 prompt tokens; Vietnamese costs several tokens a syllable, so the
# previous line is cut to its last words and placed after the glossary (the tail is kept).
PREV_WORDS = 25


def whisper_prompt(prev: str = "", variant: str = "glossary_prev") -> str | None:
    """initial_prompt for a variant, given the final text decoded just before this audio.

    The app uses "glossary_prev"; the others are the benchmark's comparison points.
    """
    tail = " ".join(prev.split()[-PREV_WORDS:])
    if variant == "glossary":
        return GLOSSARY_PROMPT
    if variant == "glossary_prev":
        return f"{GLOSSARY_PROMPT} {tail}".strip()
    if variant == "prev":
        return tail or None
    return None


def stream_hotwords(terms: Sequence[str] | None = None) -> str:
    """The words of one utterance for sherpa-onnx, in upper case; None: the thyroid hotwords.

    Given with the utterance, not when the model is loaded, because each form has its own. On 127
    pieces of the thyroid recordings both ways gave the same text (2027-01-02).
    """
    words = (" ".join(t.replace("/", " ").split()) for t in (HOTWORDS if terms is None else terms))
    return "/".join(w.upper() for w in words if w)


def write_hotwords(folder: Path) -> Path:
    """hotwords.txt for the benchmark (eval/asr); the Zipformer's tokens are upper case."""
    path = folder / "hotwords.txt"
    path.write_text("\n".join(w.upper() for w in HOTWORDS) + "\n", encoding="utf-8")
    return path


def write_bpe_vocab(bpe_model: Path, folder: Path) -> Path:
    """The "piece<TAB>score" vocabulary sherpa-onnx encodes hotwords with.

    Read straight from the SentencePiece model (a protobuf: ModelProto.pieces = field 1, each
    with piece = field 1 and score = field 2), so the sentencepiece package is not needed.
    """
    path = folder / "bpe.vocab"
    lines = [f"{piece}\t{score:g}\n" for piece, score in _pieces(bpe_model.read_bytes())]
    path.write_text("".join(lines), encoding="utf-8")
    return path


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        b = buf[i]
        i += 1
        value |= (b & 0x7F) << shift
        if not b & 0x80:
            return value, i
        shift += 7


def _fields(buf: bytes) -> Iterator[tuple[int, int, int | bytes]]:
    """(field number, wire type, value) of one protobuf message."""
    i = 0
    while i < len(buf):
        key, i = _varint(buf, i)
        field, wire = key >> 3, key & 7
        value: int | bytes
        if wire == 0:
            value, i = _varint(buf, i)
        elif wire == 1:
            value, i = buf[i : i + 8], i + 8
        elif wire == 2:
            n, i = _varint(buf, i)
            value, i = buf[i : i + n], i + n
        elif wire == 5:
            value, i = buf[i : i + 4], i + 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        yield field, wire, value


def _pieces(model: bytes) -> list[tuple[str, float]]:
    out = []
    for field, wire, value in _fields(model):
        if field != 1 or wire != 2 or not isinstance(value, bytes):
            continue
        piece, score = "", 0.0
        for f, w, v in _fields(value):
            if f == 1 and w == 2 and isinstance(v, bytes):
                piece = v.decode("utf-8")
            elif f == 2 and w == 5 and isinstance(v, bytes):
                score = struct.unpack("<f", v)[0]
        out.append((piece, score))
    return out
