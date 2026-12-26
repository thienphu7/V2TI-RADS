"""Tell when the dictation denies a finding the LLM read as present.

The TI-RADS prompt asks for no quote, so an LLM value brings no words to check. The words come
from the rules instead: what they quote for the same field of the same nodule ("không có vi vôi
hóa"), or, for a capsule break and a vertical shape, which the rules drop without a trace when
they are denied, a denial heard while nothing in the dictation says the finding. The rules only
refute a value here; they never supply one (ADR 0011, amendment 2026-12-26).
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.domain.common.text import clean_text
from app.domain.tirads.dictation.lexicon import (
    ANY_CALCIFICATION,
    DENIED_EXTENSION,
    DENIED_VERTICAL,
    MAY_SAY_EXTENSION,
    MAY_SAY_VERTICAL,
)
from app.schemas.findings import FieldValue, Suggestion

_FOCI = "nodule.echogenic_foci"
_UNSPECIFIED = "nodule.foci_unspecified"
_PUNCTATE = "punctate_echogenic_foci"
_CALCIFICATIONS = frozenset({_PUNCTATE, "macrocalcifications", "peripheral_calcifications"})
_ANY_CALCIFICATION = re.compile(ANY_CALCIFICATION)
# (field, value): how it is denied, and any words that may say it
_WHOLE_DICTATION: Mapping[tuple[str, str], tuple[re.Pattern[str], re.Pattern[str]]] = {
    ("nodule.margin", "extrathyroidal_extension"): (
        re.compile(DENIED_EXTENSION),
        re.compile(MAY_SAY_EXTENSION),
    ),
    ("nodule.shape", "taller_than_wide"): (
        re.compile(DENIED_VERTICAL),
        re.compile(MAY_SAY_VERTICAL),
    ),
}
Denials = Mapping[tuple[str, str], str]


@dataclass(frozen=True)
class Refuted:
    """The part of an LLM value the dictation denies, and the words that deny it."""

    value: FieldValue
    words: str


def denied_words(lines: Sequence[str]) -> dict[tuple[str, str], str]:
    """The values the dictation denies and never says, with the words of the last denial."""
    texts = [clean_text(line) for line in lines]
    out: dict[tuple[str, str], str] = {}
    for target, (denial, said) in _WHOLE_DICTATION.items():
        heard = [m.group(0) for text in texts for m in denial.finditer(text)]
        if heard and not any(said.search(denial.sub(" ", text)) for text in texts):
            out[target] = heard[-1]
    return out


def refuted(
    key: str, value: FieldValue, rule: Suggestion | None, denials: Denials
) -> Refuted | None:
    """What the dictation denies of an LLM value; ``rule`` is the rules' reading of the foci."""
    if isinstance(value, str):
        words = denials.get((key, value))
        return Refuted(value, words) if words else None
    if key not in (_FOCI, _UNSPECIFIED) or rule is None or rule.value != ["none"]:
        return None
    words = rule.evidence.phrase
    every = _ANY_CALCIFICATION.search(clean_text(words)) is not None
    if key == _UNSPECIFIED:
        return Refuted(value, words) if value is True and every else None
    gone = _CALCIFICATIONS if every else {_PUNCTATE}
    part = [v for v in value if v in gone] if isinstance(value, list) else []
    return Refuted(part, words) if part else None
