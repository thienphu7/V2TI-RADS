"""Read the LLM's Lung-RADS answer into suggestions (ADR 0013): no rule reads the transcript.

Every value becomes a suggestion with ``source="slm"`` evidence carrying the LLM's quote and the
transcript segment that contains it. A key or value the form does not accept is dropped. A
nodule is identified by the segment that contains its quote (``seg:<segment id>``, as the
TI-RADS rules anchor theirs), so a physician's value stays with its nodule when other lines
change; a nodule whose quote is found nowhere is identified by its place in this one answer
(``slm:<transcript hash>:<index>``), which holds only while the transcript is unchanged.
"""

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.domain.common.extraction_result import ExtractionResult, nodule_anchors
from app.domain.common.fields import is_valid_value, spec_for
from app.domain.common.registry import FieldRegistry
from app.domain.common.text import with_digits
from app.forms.fields import FieldKind
from app.schemas.findings import Evidence, FieldValue, Suggestion
from app.schemas.lungrads import LungAnswerField, LungAnswerValue, LungExtraction

_SPACES = re.compile(r"\s+")
_EDGES = " \t\n.,;:!?\"'()"


@dataclass(frozen=True)
class AnswerSegment:
    """A transcript segment as the answer's quotes are looked up in it."""

    id: str
    text: str
    at: str | None = None


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFC", text).casefold()
    return _SPACES.sub(" ", text).strip(_EDGES)


class _Quotes:
    """Find the segment a quote comes from, read as dictated or with spoken numbers as digits."""

    def __init__(self, segments: Sequence[AnswerSegment]) -> None:
        self.segments = list(segments)
        # the last two readings are what older answers quote: "năm" as a 5 (before 2026-12-25)
        # and "T4" as a level (before 2026-12-24)
        self._texts = [
            (
                s,
                _norm(s.text),
                _norm(with_digits(s.text, level_shorthand=False, years=True)),
                _norm(with_digits(s.text, level_shorthand=False)),
                _norm(with_digits(s.text)),
            )
            for s in segments
        ]

    def find(self, quote: str | None) -> AnswerSegment | None:
        """The first segment containing the quote, or None when the quote is empty or not found."""
        q = _norm(quote or "")
        if not q:
            return None
        return next((s for s, *texts in self._texts if any(q in t for t in texts)), None)


def _value(raw: LungAnswerValue) -> FieldValue:
    """The answer's value as a field value (dims keep only their known axes, rounded)."""
    if isinstance(raw, dict):
        return {k: round(float(v), 2) for k, v in raw.items()}
    if isinstance(raw, float) and raw.is_integer():
        return int(raw)
    return raw


def _usable(path: str, value: FieldValue, registry: FieldRegistry) -> bool:
    """A value the form accepts for this path (a flag must be true / false)."""
    spec = spec_for(path, registry)
    if spec is None or value is None or value == "" or value == []:
        return False
    if spec.kind is FieldKind.FLAG and not isinstance(value, bool):
        return False
    return is_valid_value(path, value, registry)


def lung_extraction_result(
    answer: LungExtraction,
    segments: Sequence[AnswerSegment],
    registry: FieldRegistry,
    label_of: Callable[[str], str],
    model: str,
    digest: str,
) -> ExtractionResult:
    """Suggestions, nodules and nodule anchors from one LLM answer for one transcript.

    Args:
        answer: The validated answer.
        segments: The transcript the answer was read from, in order.
        registry: The form's fields (values the form does not accept are dropped).
        label_of: Label of a field path (or of ``nodules.<id>``), for the evidence shown.
        model: Model that answered (named in the evidence).
        digest: ``transcript_hash`` of that transcript.
    """
    quotes = _Quotes(segments)
    fallback = segments[-1] if segments else AnswerSegment(id="", text="")

    def evidence(path: str, quote: str | None, near: AnswerSegment) -> Evidence:
        seg = quotes.find(quote) or near
        return Evidence(
            segment_id=seg.id,
            quote=quote or "",
            phrase=quote or "",
            rule=f"slm:{model}",
            rule_label=f"AI {model} → {label_of(path)}",
            at=seg.at,
            source="slm",
        )

    suggestions: dict[str, Suggestion] = {}

    def put(path: str, item: LungAnswerField, near: AnswerSegment) -> None:
        value = _value(item.value)
        if _usable(path, value, registry):
            suggestions[path] = Suggestion(value=value, evidence=evidence(path, item.quote, near))

    for path, item in answer.fields.items():
        if not path.startswith("nodules."):
            put(path, item, fallback)

    ids: list[int] = []
    nodule_evidence: dict[int, Evidence] = {}
    found: list[tuple[int, str]] = []
    positional: dict[int, str] = {}
    for i, nodule in enumerate(answer.nodules):
        nid = i + 1
        ids.append(nid)
        seg = quotes.find(nodule.quote)
        if seg is not None:
            found.append((nid, seg.id))
        else:
            positional[nid] = f"slm:{digest}:{i}"
        near = seg or fallback
        nodule_evidence[nid] = evidence(f"nodules.{nid}", nodule.quote, near)
        for key, item in nodule.fields.items():
            put(f"nodules.{nid}.{key}", item, near)
    texts = {s.id: s.text for s in segments}
    anchors = {**nodule_anchors(found, texts), **positional}
    return ExtractionResult(
        suggestions=suggestions,
        nodule_ids=ids,
        nodule_evidence=nodule_evidence,
        nodule_anchors=anchors,
    )
