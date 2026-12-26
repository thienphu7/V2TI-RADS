"""Leave out an abnormal value whose own quote denies it (spec 2026-12-24, C6).

The LLM is the only reader of a lung dictation and can turn a negation around: "không tràn dịch"
read as an effusion. This looks at the quote the LLM gave for a value, never at the dictation (no
rule reads it, ADR 0012 §2). The field is left empty and a reminder says why (owner, 2026-12-26);
nothing is filled in its place.
"""

import re
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace

from app.domain.common.extraction_result import ExtractionResult
from app.domain.common.fields import decided
from app.domain.common.registry import LESION_PREFIX
from app.domain.common.text import clean_text
from app.forms.ontology import PackOntology
from app.messages.lungrads import MSG
from app.schemas.assessment import Issue, Severity
from app.schemas.findings import FieldState, FieldValue, Suggestion

# values that say "nothing abnormal"; "không" belongs in their quote
_NORMAL: Mapping[str, frozenset[FieldValue]] = {
    "exam.known_lung_cancer": frozenset({False}),
    "incidental.significant": frozenset({False}),
    "lungs.nodule_count": frozenset({"none"}),
    "lungs.other_findings": frozenset(),
    "lungs.consolidation": frozenset({"none"}),
    "lungs.chronic_nodular_disease": frozenset({False}),
    "nodule.margin": frozenset({"smooth"}),
    "nodule.fat": frozenset({"absent"}),
    "nodule.calcification": frozenset({"none"}),
    "nodule.calcification_pattern": frozenset(),
    "nodule.cavitary": frozenset({False}),
    "nodule.juxtapleural": frozenset({"none"}),
    "nodule.pleural_contact": frozenset({False}),
    "nodule.pleural_tenting": frozenset({False}),
    "nodule.suspicious_features": frozenset(),
    "airway.nodule": frozenset({"none"}),
    "cyst.type": frozenset(),
    "cyst.component": frozenset({"none"}),
    "pleura.status": frozenset({"normal"}),
    "pleura.findings": frozenset(),
    "lymph.mediastinal_hilar": frozenset({"absent"}),
    "heart.status": frozenset({"normal"}),
    "aorta.status": frozenset({"normal"}),
    "aorta.wall_calcification": frozenset({False}),
    "coronary.calcification": frozenset({"none"}),
    "esophagus.status": frozenset({"normal"}),
    "bones.status": frozenset({"normal"}),
    "soft_tissue.status": frozenset({"normal"}),
    "breast.status": frozenset({"normal"}),
    "neck_base.status": frozenset({"normal"}),
    "adrenal.status": frozenset({"normal"}),
    "devices.status": frozenset({"none"}),
}
# "không" that is part of a finding, or that leaves it standing
_NOT_A_DENIAL = re.compile(
    r"\bkhông (?:đều|đặc hiệu|đồng nhất|hoàn toàn)\b"
    r"|\b(?:không|chưa) (?:thể )?loại trừ\b"
    r"|\b(?:bờ|viền|giới hạn|ranh giới) không rõ\b"
    r"|\b(?:không|chưa) (?:(?:có|thấy|ghi nhận|phát hiện) )?(?:thay đổi|tiến triển)\b"
)
# Consume the reporting verb with its negation so "không ghi nhận" cannot reopen a finding.
_DENIAL = re.compile(
    r"\b(?:không|ko|chưa|loại trừ)\b(?:\s+(?:hề|từng|còn|có|thấy|ghi nhận|phát hiện|kèm)\b)*"
)
# words after a denial that name nothing: "tràn dịch: không có" denies what came before it
_EMPTY = {"có", "thấy", "ghi", "nhận", "phát", "hiện", "rõ", "gì"}
_WORD = re.compile(r"\w+")
_SCOPE_CUE = re.compile(
    rf"(?P<denial>{_DENIAL.pattern})|(?P<affirmed>\b(?:có|kèm|thấy|ghi nhận|phát hiện|nhưng)\b)"
)


def _read(text: str) -> str:
    """Clean text in which a "không" that denies nothing is tied to its words ("không_đều")."""
    return _NOT_A_DENIAL.sub(lambda m: m.group(0).replace(" ", "_"), clean_text(text))


def _phrases(onto: PackOntology, key: str, value: FieldValue) -> Iterator[str]:
    """How the pack says the value, or each value of a list."""
    options = onto.values_of(key)
    for one in value if isinstance(value, list) else [value]:
        if isinstance(one, str) and one in options:
            yield from (_read(p) for p in options[one].say)


def _stands(phrases: Sequence[str], after: str) -> bool:
    """Whether an affirmative clause names a finding before the next polarity cue."""
    cues = list(_SCOPE_CUE.finditer(after))
    for i, cue in enumerate(cues):
        end = cues[i + 1].start() if i + 1 < len(cues) else len(after)
        if cue.lastgroup == "affirmed" and any(p in after[cue.end() : end] for p in phrases):
            return True
    return False


def denied(onto: PackOntology, key: str, value: FieldValue, quote: str) -> bool:
    """Whether the quote of an abnormal value denies something.

    Not when the negation belongs to the finding ("bờ không đều"), nor when the finding is said
    before the denial of something else ("tràn dịch, không tràn khí") or anew after it ("không
    giãn phế nang, có xơ hóa").
    """
    normal = _NORMAL.get(key)
    if normal is None or value is None or value == [] or value == "":
        return False
    if not isinstance(value, list | dict) and value in normal:
        return False
    text = _read(quote)
    hit = _DENIAL.search(text)
    if hit is None:
        return False
    before, after = text[: hit.start()], text[hit.end() :]
    phrases = list(_phrases(onto, key, value))
    if _stands(phrases, after):
        return False
    said_first = any(p in before for p in phrases)
    return not (said_first and set(_WORD.findall(after)) - _EMPTY)


def denied_part(onto: PackOntology, key: str, value: FieldValue, quote: str) -> FieldValue:
    """The part of a value its quote denies: the value itself, some values of a list, or None.

    A value of a list that the quote does not name is taken as denied with the others only when
    nothing is said before the denial, where it could be meant.
    """
    if not isinstance(value, list):
        return value if denied(onto, key, value, quote) else None
    text = _read(quote)
    hit = _DENIAL.search(text)
    said_before = hit is not None and bool(_WORD.search(text[: hit.start()]))

    def named(one: str) -> bool:
        return any(p in text for p in _phrases(onto, key, one))

    others_named = any(named(v) for v in value)
    part = [
        v
        for v in value
        if denied(onto, key, [v], quote) and (named(v) or not (said_before and others_named))
    ]
    return part or None


def withhold_denied(read: ExtractionResult, onto: PackOntology) -> ExtractionResult:
    """The reading without the values their own quote denies; those move to ``denied``."""
    suggestions: dict[str, Suggestion] = {}
    held: dict[str, Suggestion] = {}
    for path, found in read.suggestions.items():
        key = _key(path)
        part = (
            denied_part(onto, key, found.value, found.evidence.quote)
            if key in onto.fields
            else None
        )
        if part is None:
            suggestions[path] = found
            continue
        held[path] = found.model_copy(update={"value": part})
        if isinstance(found.value, list) and isinstance(part, list):
            rest = [v for v in found.value if v not in part]
            if rest:
                suggestions[path] = found.model_copy(update={"value": rest})
    return replace(read, suggestions=suggestions, denied=held)


def _key(path: str) -> str:
    parts = path.split(".")
    return LESION_PREFIX + parts[2] if parts[0] == "nodules" and len(parts) == 3 else path


def negated_quote_issues(
    held: Mapping[str, Suggestion],
    fields: Mapping[str, FieldState],
    labels: Mapping[int, str],
    onto: PackOntology,
) -> list[Issue]:
    """One reminder per withheld value, until the physician decides the field."""
    issues: list[Issue] = []
    for path, found in held.items():
        if (state := fields.get(path)) is None or decided(state):
            continue
        key, parts = _key(path), path.split(".")
        options = onto.values_of(key)
        shown: Sequence[FieldValue] = (
            found.value if isinstance(found.value, list) else [found.value]
        )
        values = ", ".join(options[v].label for v in shown if isinstance(v, str) and v in options)
        label = onto.fields[key].label
        nid = int(parts[1]) if key != path else -1  # -1: a field of the exam
        text = MSG["LUNGRADS_NEGATED_QUOTE"].format_map(
            defaultdict(
                str,
                where=f"{labels[nid]}: " if nid in labels else "",
                feature=f"{label}: {values}" if values else label,
                quote=found.evidence.quote,
            )
        )
        issues.append(
            Issue(
                code="LUNGRADS_NEGATED_QUOTE", severity=Severity.WARNING, field=path, message=text
            )
        )
    return issues
