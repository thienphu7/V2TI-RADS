"""What reading a dictation gives, for any RADS system: suggestions by field path and nodules."""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.schemas.findings import Evidence, Suggestion


@dataclass(frozen=True)
class SegmentInput:
    """One final transcript segment."""

    id: str
    text: str
    at: str | None = None


@dataclass(frozen=True)
class ExtractionResult:
    """Suggestions keyed by field path, plus the nodules that were mentioned."""

    suggestions: dict[str, Suggestion]
    nodule_ids: list[int]
    nodule_evidence: dict[int, Evidence]
    # nodule id -> identity that survives renumbering (see nodule_anchors)
    nodule_anchors: dict[int, str] = field(default_factory=dict)
    # LLM values left out of ``suggestions`` because the dictation denies them, each with the
    # words that deny it: only for a reminder, never a value of the draft
    denied: dict[str, Suggestion] = field(default_factory=dict)


def nodule_anchors(
    nodules: Sequence[tuple[int, str]], segment_texts: dict[str, str]
) -> dict[int, str]:
    """Identity of each nodule, tied to the transcript segment that introduced it.

    Segment ids are stable across edits, so a nodule that is the only one introduced in its
    segment keeps its identity when the segment is reworded, other segments change, or nodules
    before it disappear. When a segment introduces several nodules, their order within it is
    only trusted for that exact text: editing such a segment gives them new identities, so a
    physician edit is never carried over to a neighbour by position.

    Args:
        nodules: (nodule id, id of the segment that introduced it), in dictation order.
        segment_texts: Current text of each segment.

    Returns:
        Nodule id -> anchor string.
    """
    per_segment: dict[str, list[int]] = {}
    for nid, segment_id in nodules:
        per_segment.setdefault(segment_id, []).append(nid)
    out: dict[int, str] = {}
    for segment_id, ids in per_segment.items():
        if len(ids) == 1:
            out[ids[0]] = f"seg:{segment_id}"
            continue
        text = segment_texts.get(segment_id, "")
        digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
        for ordinal, nid in enumerate(ids, start=1):
            out[nid] = f"seg:{segment_id}:{ordinal}:{digest}"
    return out
