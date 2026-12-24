"""The enrollment reading and what one recording of it teaches about a physician's voice.

The reading is written the way physicians dictate a nodule (180 synthetic dictations of the
department, compared 2026-11-15): one block per nodule, one line per breath, in their order -
location with "có nhân" + composition + echogenicity, margin with definition, axis, then foci -
and in their own most frequent wording ("bờ đều giới hạn rõ", "bên trong không có vi vôi hóa",
"có các nốt tăng âm lấm tấm", "trục lớn vuông góc"). Every value of the eight fields a voice
profile may learn appears at least once; the two last blocks hold values these dictations
never use. Every phrase must be read by the dictation rules as its value (checked by tests).
About 65 s of dictation (owner decisions 2026-11-15: full version, physicians' wording).

The analysis aligns what ASR wrote with the script word by word and, for each phrase, says
whether it was heard as said, misheard in a way the shared rules already read correctly,
misheard in a way a voice-profile variant could fix (a proposal, not saved here), misheard in
a way that must not be learned, or not heard at all.
"""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cache

from app.domain.common.extraction_result import SegmentInput
from app.domain.common.text import clean_text
from app.domain.tirads.dictation.extraction import extract
from app.domain.tirads.dictation.lexicon import OPEN_NODULE
from app.domain.tirads.dictation.voice import (
    VariantProblem,
    VoiceVariantSpec,
    check_variant,
    compile_variants,
    sounds_like,
)
from app.forms.tirads import get_ontology

# rarely dictated, long, or not a property of one nodule
LEFT_OUT = frozenset(
    {
        ("nodule.composition", "indeterminate_calcification"),
        ("nodule.echogenicity", "indeterminate"),
        ("nodule.margin", "indeterminate"),
        ("nodule.margin", "extrathyroidal_extension"),
        ("nodule.segment", "scattered"),
    }
)
_WORD = re.compile(r"\w+")

_Found = tuple[tuple[str, str, str], ...]
# nodule blocks -> lines as read, each with the phrases in it as (field, value, words)
_READING: tuple[tuple[tuple[str, _Found], ...], ...] = (
    (
        (
            "thùy phải một phần ba trên có nhân đặc rất giảm âm",
            (
                ("nodule.lobe", "right", "thùy phải"),
                ("nodule.segment", "upper", "một phần ba trên"),
                ("nodule.composition", "solid", "đặc"),
                ("nodule.echogenicity", "very_hypoechoic", "rất giảm âm"),
            ),
        ),
        (
            "bờ không đều giới hạn rõ",
            (
                ("nodule.margin", "irregular", "bờ không đều"),
                ("nodule.definition", "well_defined", "giới hạn rõ"),
            ),
        ),
        ("trục lớn vuông góc", (("nodule.shape", "taller_than_wide", "trục lớn vuông góc"),)),
        (
            "có các nốt tăng âm lấm tấm",
            (("nodule.echogenic_foci", "punctate_echogenic_foci", "nốt tăng âm lấm tấm"),),
        ),
    ),
    (
        (
            "thùy trái một phần ba giữa có nhân đặc giảm âm",
            (
                ("nodule.lobe", "left", "thùy trái"),
                ("nodule.segment", "middle", "một phần ba giữa"),
                ("nodule.composition", "solid", "đặc"),
                ("nodule.echogenicity", "hypoechoic", "giảm âm"),
            ),
        ),
        (
            "bờ đều giới hạn rõ",
            (
                ("nodule.margin", "smooth", "bờ đều"),
                ("nodule.definition", "well_defined", "giới hạn rõ"),
            ),
        ),
        (
            "trục lớn song song bề mặt da",
            (("nodule.shape", "wider_than_tall", "trục lớn song song bề mặt da"),),
        ),
        (
            "bên trong không có vi vôi hóa",
            (("nodule.echogenic_foci", "none", "không có vi vôi hóa"),),
        ),
    ),
    (
        (
            "thùy phải một phần ba dưới có nhân hỗn hợp",
            (
                ("nodule.lobe", "right", "thùy phải"),
                ("nodule.segment", "lower", "một phần ba dưới"),
                ("nodule.composition", "mixed_cystic_solid", "hỗn hợp"),
            ),
        ),
        ("chủ yếu tổ chức đặc đồng âm", (("nodule.echogenicity", "isoechoic", "đồng âm"),)),
        (
            "bờ đều giới hạn rõ",
            (
                ("nodule.margin", "smooth", "bờ đều"),
                ("nodule.definition", "well_defined", "giới hạn rõ"),
            ),
        ),
        ("trục song song", (("nodule.shape", "wider_than_tall", "trục song song"),)),
        (
            "bên trong có vôi hóa thô",
            (("nodule.echogenic_foci", "macrocalcifications", "vôi hóa thô"),),
        ),
    ),
    (
        (
            "thùy trái có nhân đặc tăng âm",
            (
                ("nodule.lobe", "left", "thùy trái"),
                ("nodule.composition", "solid", "đặc"),
                ("nodule.echogenicity", "hyperechoic", "tăng âm"),
            ),
        ),
        (
            "bờ không đều giới hạn rõ",
            (
                ("nodule.margin", "irregular", "bờ không đều"),
                ("nodule.definition", "well_defined", "giới hạn rõ"),
            ),
        ),
        ("trục lớn song song", (("nodule.shape", "wider_than_tall", "trục lớn song song"),)),
        ("không vôi hóa", (("nodule.echogenic_foci", "none", "không vôi hóa"),)),
    ),
    # values the department's dictations never use, kept so a profile can learn them too
    (
        (
            "thùy trái một phần ba dưới có nang trống âm",
            (
                ("nodule.lobe", "left", "thùy trái"),
                ("nodule.segment", "lower", "một phần ba dưới"),
                ("nodule.composition", "cystic", "nang"),
                ("nodule.echogenicity", "anechoic", "trống âm"),
            ),
        ),
        ("bờ không rõ", (("nodule.margin", "ill_defined", "bờ không rõ"),)),
        (
            "có vôi hóa viền",
            (("nodule.echogenic_foci", "peripheral_calcifications", "vôi hóa viền"),),
        ),
    ),
    (
        (
            "eo tuyến có nhân bọt biển",
            (
                ("nodule.lobe", "isthmus", "eo tuyến"),
                ("nodule.composition", "spongiform", "bọt biển"),
            ),
        ),
        (
            "bờ đa cung giới hạn không rõ",
            (
                ("nodule.margin", "lobulated", "bờ đa cung"),
                ("nodule.definition", "ill_defined", "giới hạn không rõ"),
            ),
        ),
        (
            "có đuôi sao chổi lớn",
            (("nodule.echogenic_foci", "large_comet_tail", "đuôi sao chổi lớn"),),
        ),
    ),
)


@dataclass(frozen=True)
class Phrase:
    """One value of one field, as the physician reads it."""

    field_key: str
    value: str
    text: str


@dataclass(frozen=True)
class ScriptLine:
    """One nodule of the reading and the phrases it holds, in reading order.

    ``chunks`` are its lines as a physician dictates them, one breath each; ``text`` is the
    same words in one string (what the analysis aligns with).
    """

    text: str
    phrases: tuple[Phrase, ...]
    chunks: tuple[str, ...] = ()


@dataclass(frozen=True)
class EnrollmentScript:
    """The whole reading; ``version`` changes whenever its wording does."""

    lines: tuple[ScriptLine, ...]
    left_out: frozenset[tuple[str, str]]
    version: str
    word_count: int


class PhraseStatus(StrEnum):
    """What ASR made of one phrase of the reading."""

    HEARD = "heard"  # written as said
    KNOWN = "known"  # misheard, but the shared rules already read it as meant
    PROPOSED = "proposed"  # misheard; a profile variant would read it as meant
    REFUSED = "refused"  # misheard in a way that must not be learned
    MISSED = "missed"  # nothing written for it


@dataclass(frozen=True)
class PhraseResult:
    """One phrase of the reading and what ASR wrote for it."""

    phrase: Phrase
    heard: str
    status: PhraseStatus
    problem: VariantProblem | None = None


@cache
def enrollment_script() -> EnrollmentScript:
    """The enrollment reading (see the module docstring)."""
    lines = []
    for block in _READING:
        chunks = tuple(text for text, _ in block)
        phrases = tuple(Phrase(f, v, t) for _, found in block for f, v, t in found)
        lines.append(ScriptLine(" ".join(chunks), phrases, chunks))
    joined = "\n".join(line.text for line in lines)
    return EnrollmentScript(
        lines=tuple(lines),
        left_out=LEFT_OUT,
        version=hashlib.sha256(joined.encode("utf-8")).hexdigest()[:12],
        word_count=len(joined.split()),
    )


def _words(text: str) -> list[str]:
    return _WORD.findall(clean_text(text))


def _align(said: list[str], written: list[str]) -> list[int | None]:
    """For each said word, the written word aligned to it (None when ASR dropped it)."""
    n, m = len(said), len(written)
    cost = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        cost[i][0] = i
    for j in range(m + 1):
        cost[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            same = said[i - 1] == written[j - 1]
            cost[i][j] = min(
                cost[i - 1][j] + 1, cost[i][j - 1] + 1, cost[i - 1][j - 1] + (0 if same else 1)
            )
    pairs: list[int | None] = [None] * n
    i, j = n, m
    while i and j:
        same = said[i - 1] == written[j - 1]
        if cost[i][j] == cost[i - 1][j - 1] + (0 if same else 1):
            pairs[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif cost[i][j] == cost[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return pairs


def _reads_as(phrase: Phrase, heard: str, specs: Sequence[VoiceVariantSpec] = ()) -> bool:
    """Whether the rules (plus ``specs``) read ``heard`` in its slot as the phrase's value."""
    if phrase.field_key == "nodule.lobe":
        text = f"{heard} {OPEN_NODULE}"
    elif phrase.field_key == "nodule.segment":
        lobe = get_ontology().field("nodule.lobe").values["right"].say[0]
        text = f"{lobe} {heard} {OPEN_NODULE}"
    else:
        text = f"{OPEN_NODULE} {heard}"
    result = extract([SegmentInput(id="s", text=text)], compile_variants(specs))
    got = result.suggestions.get(f"nodules.1.{phrase.field_key.split('.', 1)[1]}")
    value = None if got is None else got.value
    return value == phrase.value or (isinstance(value, list) and phrase.value in value)


def _judge(phrase: Phrase, heard: str, reading_ok: bool) -> PhraseResult:
    if not heard:
        return PhraseResult(phrase, heard, PhraseStatus.MISSED)
    said = " ".join(_words(phrase.text))
    if heard == said:
        return PhraseResult(phrase, heard, PhraseStatus.HEARD)
    spec = VoiceVariantSpec(phrase.field_key, phrase.value, heard)
    problem = check_variant(spec)
    if problem is VariantProblem.STANDARD_PHRASE and _reads_as(phrase, heard):
        return PhraseResult(phrase, heard, PhraseStatus.KNOWN)
    if problem is None and not reading_ok:
        problem = VariantProblem.READING_MISMATCH
    elif problem is None and not sounds_like(heard, said):
        problem = VariantProblem.SOUNDS_DIFFERENT
    if problem is None and _reads_as(phrase, heard, [spec]):
        return PhraseResult(phrase, heard, PhraseStatus.PROPOSED)
    return PhraseResult(phrase, heard, PhraseStatus.REFUSED, problem)


# below this share of script words written exactly, the recording is not a reading of the
# script (lines skipped, repeated or another text): alignment is unreliable, learn nothing
MIN_READING_MATCH = 0.6


def reading_match(script: EnrollmentScript, written: str) -> float:
    """Share of the script's words that ASR wrote exactly, in order."""
    said = _words(" ".join(line.text for line in script.lines))
    heard_words = _words(written)
    pairs = _align(said, heard_words)
    exact = sum(1 for i, j in enumerate(pairs) if j is not None and heard_words[j] == said[i])
    return exact / len(said) if said else 0.0


def analyse_reading(script: EnrollmentScript, written: str) -> list[PhraseResult]:
    """What ASR made of each phrase of the reading, in reading order."""
    said: list[str] = []
    spans: list[tuple[Phrase, int, int]] = []
    for line in script.lines:
        rest = _words(line.text)
        offset = len(said)
        cursor = 0
        for phrase in line.phrases:
            words = _words(phrase.text)
            start = next(k for k in range(cursor, len(rest)) if rest[k : k + len(words)] == words)
            spans.append((phrase, offset + start, offset + start + len(words)))
            cursor = start + len(words)
        said += rest
    heard_words = _words(written)
    pairs = _align(said, heard_words)
    reading_ok = reading_match(script, written) >= MIN_READING_MATCH
    results = []
    for phrase, start, end in spans:
        hit = [j for j in pairs[start:end] if j is not None]
        heard = " ".join(heard_words[min(hit) : max(hit) + 1]) if hit else ""
        results.append(_judge(phrase, heard, reading_ok))
    return results
