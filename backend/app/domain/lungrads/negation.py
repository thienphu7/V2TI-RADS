"""Remind the physician when the words behind an abnormal value deny it (spec 2026-12-24, C6).

The LLM is the only reader of a lung dictation and can turn a negation around: "không tràn dịch"
read as an effusion. This looks at the quote the LLM gave for a value, never at the dictation (no
rule reads it, ADR 0012 §2), and only writes a reminder: the value stays as it is.
"""

import re
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence

from app.domain.common.registry import LESION_PREFIX
from app.domain.common.text import clean_text
from app.forms.ontology import PackOntology
from app.messages.lungrads import MSG
from app.schemas.assessment import Issue, Severity
from app.schemas.findings import FieldState, FieldValue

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
    r"\bkhông (?:đều|đặc hiệu|đồng nhất|hoàn toàn|thay đổi|(?:thể )?loại trừ)\b"
    r"|\b(?:bờ|viền|giới hạn|ranh giới) không rõ\b"
)
_DENIAL = re.compile(r"\b(?:không|ko|chưa|loại trừ)\b")
# words after a denial that name nothing: "tràn dịch: không có" denies what came before it
_EMPTY = {"có", "thấy", "ghi", "nhận", "phát", "hiện", "rõ", "gì"}
_WORD = re.compile(r"\w+")


def _phrases(onto: PackOntology, key: str, value: FieldValue) -> Iterator[str]:
    """How the pack says the value, or each value of a list."""
    options = onto.values_of(key)
    for one in value if isinstance(value, list) else [value]:
        if isinstance(one, str) and one in options:
            yield from (clean_text(p) for p in options[one].say)


def denied(onto: PackOntology, key: str, value: FieldValue, quote: str) -> bool:
    """Whether the quote of an abnormal value denies something.

    Not when the negation belongs to the finding ("bờ không đều"), nor when the finding is said
    first and something else is denied after it ("tràn dịch, không tràn khí").
    """
    normal = _NORMAL.get(key)
    if normal is None or value is None or value == [] or value == "":
        return False
    if not isinstance(value, list | dict) and value in normal:
        return False
    text = _NOT_A_DENIAL.sub(" ", clean_text(quote))
    hit = _DENIAL.search(text)
    if hit is None:
        return False
    before, after = text[: hit.start()], text[hit.end() :]
    said_first = any(p in before for p in _phrases(onto, key, value))
    return not (said_first and set(_WORD.findall(after)) - _EMPTY)


def negated_quote_issues(
    fields: Mapping[str, FieldState], labels: Mapping[int, str], onto: PackOntology
) -> list[Issue]:
    """One reminder per abnormal LLM value whose quote denies it."""
    issues: list[Issue] = []
    for path, state in fields.items():
        evidence = state.evidence
        if state.overridden or evidence is None or evidence.source != "slm":
            continue
        parts = path.split(".")
        nodule = parts[0] == "nodules" and len(parts) == 3
        key = LESION_PREFIX + parts[2] if nodule else path
        if key not in onto.fields or not denied(onto, key, state.value, evidence.quote):
            continue
        options = onto.values_of(key)
        shown: Sequence[FieldValue] = (
            state.value if isinstance(state.value, list) else [state.value]
        )
        values = ", ".join(options[v].label for v in shown if isinstance(v, str) and v in options)
        label = onto.fields[key].label
        text = MSG["LUNGRADS_NEGATED_QUOTE"].format_map(
            defaultdict(
                str,
                where=f"{labels[int(parts[1])]}: " if nodule and int(parts[1]) in labels else "",
                feature=f"{label}: {values}" if values else label,
                quote=evidence.quote,
            )
        )
        issues.append(
            Issue(
                code="LUNGRADS_NEGATED_QUOTE", severity=Severity.WARNING, field=path, message=text
            )
        )
    return issues
