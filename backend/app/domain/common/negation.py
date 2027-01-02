"""Leave out an abnormal value whose own quote denies it (spec 2026-12-24, C6).

The LLM is the only reader of a form pack's dictation and can turn a negation around: "không tràn
dịch" read as an effusion. This looks at the quote the LLM gave for a value, never at the
dictation (no rule reads it, ADR 0012 §2). The field is left empty and a reminder says why (owner,
2026-12-26); nothing is filled in its place.
"""

import re
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace

from app.domain.common.extraction_result import ExtractionResult
from app.domain.common.fields import decided
from app.domain.common.registry import field_key
from app.domain.common.text import clean_text
from app.forms.fields import FieldKind
from app.forms.ontology import PackOntology, PackValue
from app.schemas.assessment import Issue, Severity
from app.schemas.findings import FieldState, FieldValue, Suggestion

# "không" that is part of a finding, or that leaves it standing
_NOT_A_DENIAL = re.compile(
    r"\bkhông (?:đều|đặc hiệu|đồng nhất|hoàn toàn)\b"
    r"|\b(?:không|chưa) (?:thể )?loại trừ\b"
    r"|\b(?:bờ|viền|giới hạn|ranh giới) không rõ\b"
    r"|\b(?:không|chưa) (?:(?:có|thấy|ghi nhận|phát hiện) )?(?:thay đổi|tiến triển)\b"
    r"|\b(?:bi)?rads không\b"  # category 0, as it is said
)
# Consume the reporting verb with its negation so "không ghi nhận" cannot reopen a finding.
_DENIAL = re.compile(
    r"\b(?:không|ko|chưa|loại trừ)\b(?:\s+(?:hề|từng|còn|có|thấy|ghi nhận|phát hiện|kèm)\b)*"
)
# words after a denial that name nothing: "tràn dịch: không có" denies what came before it
_EMPTY = {"có", "thấy", "ghi", "nhận", "phát", "hiện", "rõ", "gì"}
_WORD = re.compile(r"\w+")
_CLAUSE = re.compile(r"[,;.]")
# between a denial and the finding it denies: "không có dấu hiệu thải thuốc"
_DENIED_NEXT = re.compile(
    rf"(?:{_DENIAL.pattern})(?:\s+(?:dấu hiệu|hình ảnh|hiện tượng|tình trạng|vùng|ổ|rõ))*\s*$"
)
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


def _negative(texts: Sequence[str]) -> bool:
    return any(_DENIAL.search(_read(text)) for text in texts)


def _says(v: PackValue) -> list[str]:
    """Every text the pack says a value with."""
    return [v.label, v.report or "", *v.say]


def pack_normal(onto: PackOntology) -> dict[str, frozenset[FieldValue]]:
    """The checked fields of a form pack, and the values a negation belongs to.

    Those are the benign values and every value the pack itself says with one ("không thải
    thuốc"). Checked: flags, lists, and choices with such a value; a side, a zone or a category
    is not. A finding that only has a negation in its name ("thải thuốc, không ở ngoại vi") is
    still withheld when the finding itself is denied (``DenialCheck.denied``).
    """
    normal: dict[str, frozenset[FieldValue]] = {}
    for key, spec in onto.fields.items():
        if spec.kind is FieldKind.FLAG and not _negative([spec.label]):
            normal[key] = frozenset({False})
        elif spec.kind in (FieldKind.CHOICE, FieldKind.MULTI) and not spec.values_from:
            found = frozenset(
                value for value, v in onto.values_of(key).items() if v.benign or _negative(_says(v))
            )
            if found or spec.kind is FieldKind.MULTI:
                normal[key] = found
    return normal


@dataclass(frozen=True)
class DenialCheck:
    """The check for one form.

    Attributes:
        onto: The form's ontology: how each value is said.
        normal: The fields that are checked, each with its values that say "nothing abnormal"
            (a negation belongs in their quote). A field that is not listed is never checked.
        all_normal: Every value of ``normal`` does say so, and is never withheld. Else, as in
            ``pack_normal``, some are findings that only have a negation in their name.
    """

    onto: PackOntology
    normal: Mapping[str, frozenset[FieldValue]]
    all_normal: bool = False

    def _named_finding_denied(self, key: str, value: FieldValue, text: str) -> bool:
        """Whether a finding with a negation in its own name is denied itself.

        Only the word the finding starts with counts: "không thải thuốc" denies "thải thuốc, không
        ở ngoại vi", "thải thuốc không ở ngoại vi" does not.
        """
        option = self.onto.values_of(key).get(value) if isinstance(value, str) else None
        if option is None or option.benign or not _negative(_says(option)):
            return False
        phrases = [p for p in map(_read, option.say) if not _DENIAL.match(p)]
        heads = {words[0] for p in phrases if (words := _WORD.findall(p))}
        found = [m.start() for m in _WORD.finditer(text) if m.group() in heads]
        if not found:
            return False
        if all(_DENIED_NEXT.search(text[:at]) for at in found):
            return True
        # "thải thuốc: không có"
        last = _CLAUSE.split(text.rstrip(" .,;"))[-1]
        hit = _DENIAL.search(last)
        return (
            hit is not None
            and bool(heads & set(_WORD.findall(last[: hit.start()])))
            and not set(_WORD.findall(last[hit.end() :])) - _EMPTY
        )

    def denied(self, key: str, value: FieldValue, quote: str) -> bool:
        """Whether the quote of an abnormal value denies something.

        Not when the negation belongs to the finding ("bờ không đều"), nor when the finding is said
        before the denial of something else ("tràn dịch, không tràn khí") or anew after it ("không
        giãn phế nang, có xơ hóa").
        """
        normal = self.normal.get(key)
        if normal is None or value is None or value == [] or value == "":
            return False
        if isinstance(value, list) and set(value) <= normal:
            return False
        text = _read(quote)
        if not isinstance(value, list | dict) and value in normal:
            return not self.all_normal and self._named_finding_denied(key, value, text)
        hit = _DENIAL.search(text)
        if hit is None:
            return False
        before, after = text[: hit.start()], text[hit.end() :]
        phrases = list(_phrases(self.onto, key, value))
        if _stands(phrases, after):
            return False
        said_first = any(p in before for p in phrases)
        return not (said_first and set(_WORD.findall(after)) - _EMPTY)

    def denied_part(self, key: str, value: FieldValue, quote: str) -> FieldValue:
        """The part of a value its quote denies: the value itself, some values of a list, or None.

        A value of a list that the quote does not name is taken as denied with the others only when
        nothing is said before the denial, where it could be meant.
        """
        if not isinstance(value, list):
            return value if self.denied(key, value, quote) else None
        text = _read(quote)
        hit = _DENIAL.search(text)
        said_before = hit is not None and bool(_WORD.search(text[: hit.start()]))

        def named(one: str) -> bool:
            return any(p in text for p in _phrases(self.onto, key, one))

        others_named = any(named(v) for v in value)
        part = [
            v
            for v in value
            if self.denied(key, [v], quote) and (named(v) or not (said_before and others_named))
        ]
        return part or None

    def withhold(self, read: ExtractionResult) -> ExtractionResult:
        """The reading without the values their own quote denies; those move to ``denied``."""
        suggestions: dict[str, Suggestion] = {}
        held: dict[str, Suggestion] = {}
        for path, found in read.suggestions.items():
            key = field_key(path)
            part = (
                self.denied_part(key, found.value, found.evidence.quote)
                if key in self.onto.fields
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

    def issues(
        self,
        held: Mapping[str, Suggestion],
        fields: Mapping[str, FieldState],
        labels: Mapping[int, str],
        code: str,
        text: str,
    ) -> list[Issue]:
        """One reminder per withheld value, until the physician decides the field.

        ``text`` is the message of ``code``, with ``{where}``, ``{feature}`` and ``{quote}``.
        """
        issues: list[Issue] = []
        for path, found in held.items():
            if (state := fields.get(path)) is None or decided(state):
                continue
            key, parts = field_key(path), path.split(".")
            options = self.onto.values_of(key)
            shown: Sequence[FieldValue] = (
                found.value if isinstance(found.value, list) else [found.value]
            )
            values = ", ".join(
                options[v].label for v in shown if isinstance(v, str) and v in options
            )
            label = self.onto.fields[key].label
            nid = int(parts[1]) if key != path else -1  # -1: a field of the exam
            message = text.format_map(
                defaultdict(
                    str,
                    where=f"{labels[nid]}: " if nid in labels else "",
                    feature=f"{label}: {values}" if values else label,
                    quote=found.evidence.quote,
                )
            )
            issues.append(Issue(code=code, severity=Severity.WARNING, field=path, message=message))
        return issues
