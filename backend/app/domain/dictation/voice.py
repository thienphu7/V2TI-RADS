"""One physician's ASR confusions (voice profile) as extra lexicon rules.

A variant says "when ASR writes ``heard``, this physician said ``value`` of ``field_key``"
(e.g. "từ trái" -> left lobe). Variants stay out of the shared ontology: they are added to
the lexicon only for reports dictated with that physician's profile, after the standard
rules, and every match they produce is marked approximate like the ontology's ``asr`` rules.

Safety limits, from the closed-slot evaluation of 2026-11-15 (.local/git-tracking/context-slot):
only closed-value nodule features; a variant may not redefine a standard phrase; a lobe
variant must keep the side it was heard with, so it fixes the word but never the side.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.domain.dictation.lexicon import (
    COMPILED,
    SIDE_WORDS,
    CompiledRule,
    EventKind,
    N,
    Rule,
    compile_rule,
)
from app.domain.dictation.text import syllable_distance, tokenize
from app.ontology import get_ontology

# closed-value nodule features a profile may teach, and the extractor event each one feeds
VOICE_FIELDS: dict[str, EventKind] = {
    "nodule.lobe": EventKind.LOBE,
    "nodule.segment": EventKind.SEGMENT,
    "nodule.composition": EventKind.COMPOSITION,
    "nodule.echogenicity": EventKind.ECHOGENICITY,
    "nodule.shape": EventKind.SHAPE,
    "nodule.margin": EventKind.MARGIN,
    "nodule.definition": EventKind.BOUNDARY,
    "nodule.echogenic_foci": EventKind.FOCI,
}


class VariantProblem(StrEnum):
    """Why a variant cannot be used."""

    FIELD_NOT_ALLOWED = "field_not_allowed"
    UNKNOWN_VALUE = "unknown_value"
    NO_WORDS = "no_words"
    SIDE_MISMATCH = "side_mismatch"
    STANDARD_PHRASE = "standard_phrase"
    SOUNDS_DIFFERENT = "sounds_different"
    READING_MISMATCH = "reading_mismatch"


@dataclass(frozen=True)
class VoiceVariantSpec:
    """What ASR wrote (``heard``) and the value this physician meant by it."""

    field_key: str
    value: str
    heard: str


def _canonical(heard: str) -> tuple[list[str], str]:
    """Words of the phrase (numbers as None) and its form in the canonical stream."""
    tokens = tokenize(heard)
    words = [t.text if t.value is None else "" for t in tokens]
    stream = " ".join(w or f"#{i}" for i, w in enumerate(words))
    return words, stream


def check_variant(spec: VoiceVariantSpec) -> VariantProblem | None:
    """The reason a variant is unsafe, or None when it may be used."""
    if spec.field_key not in VOICE_FIELDS:
        return VariantProblem.FIELD_NOT_ALLOWED
    if spec.value not in get_ontology().field(spec.field_key).values:
        return VariantProblem.UNKNOWN_VALUE
    words, stream = _canonical(spec.heard)
    if not any(words):
        return VariantProblem.NO_WORDS
    for _, pattern in COMPILED:
        match = pattern.match(stream)
        if match is not None and match.end() == len(stream):
            return VariantProblem.STANDARD_PHRASE
    if spec.field_key == "nodule.lobe" and spec.value in SIDE_WORDS:
        other = SIDE_WORDS["left" if spec.value == "right" else "right"]
        if SIDE_WORDS[spec.value] not in words or other in words:
            return VariantProblem.SIDE_MISMATCH
    return None


# A misheard syllable must sound like the one said: the lobe confusions the rules already list
# reach 1.4 ("thì"), the physician-specific "từ" 1.9; unrelated words are far above.
MAX_SYLLABLE_DISTANCE = 2.0


def sounds_like(heard: str, said: str) -> bool:
    """Whether ``heard`` can be a mishearing of ``said``: as many syllables, each close."""
    heard_words, said_words = heard.split(), said.split()
    if len(heard_words) != len(said_words):
        return False
    return all(
        syllable_distance(h, s) <= MAX_SYLLABLE_DISTANCE
        for h, s in zip(heard_words, said_words, strict=True)
    )


def compile_variants(specs: Sequence[VoiceVariantSpec]) -> list[CompiledRule]:
    """Lexicon rules for a profile's variants; unsafe variants are skipped, never applied."""
    rules: list[CompiledRule] = []
    for spec in specs:
        if check_variant(spec) is not None:
            continue
        words, stream = _canonical(spec.heard)
        pattern = " ".join(re.escape(w) if w else N for w in words)
        rule = Rule(
            id=f"voice:{spec.field_key}:{spec.value}:{stream}",
            kind=VOICE_FIELDS[spec.field_key],
            pattern=pattern,
            value=spec.value,
            fuzzy=True,
        )
        rules.append(compile_rule(rule))
    return rules
