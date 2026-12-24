"""Physician values on nodules: stored by path, tied to their nodule by its anchor."""

from collections.abc import Callable
from datetime import UTC, datetime

from app.core.errors import InvalidFieldError, NoduleMovedError
from app.domain.common.fields import ResolvedOverrides, manual_anchor, nodule_path_parts
from app.domain.common.issues import orphaned_override_issue
from app.domain.tirads.dictation.extraction import ExtractionResult
from app.schemas.assessment import Issue
from app.schemas.findings import Override
from app.schemas.reports import ReportEvent, StoredReport
from app.services.rads.base import RadsSystem

# transcript changes that can renumber nodules (appending a segment never does)
_RENUMBERING_EVENTS = {"segment_edited", "segment_deleted"}
# a value saved before anchors existed whose nodule can no longer be proven
_UNVERIFIED_ANCHOR = "legacy:unverified"
# storage keys for values moved aside by store_override: far above dictated (1, 2, ...) and
# hand-added (1000, ...) nodule ids, so they are never read as a current nodule's path
SPARE_NODULE_KEY = 100_000


def store_override(
    overrides: dict[str, Override], path: str, value: Override, resolved: ResolvedOverrides
) -> None:
    """Store a physician value under ``path`` without losing a value kept for another nodule.

    Stored nodule paths are only storage keys: each value carries its nodule's anchor and is
    re-keyed on read. The number in ``path`` may therefore already hold a value that now
    applies to another nodule (renumbered) or to none (orphaned, still shown as a reminder);
    that value moves to a free key instead of being overwritten. Values that apply to this
    same field under an older number are replaced.

    Args:
        overrides: The report's stored values, changed in place.
        path: Current path of the field.
        value: The new value.
        resolved: Physician values as they applied before this write.
    """
    for stored in [k for k, cur in resolved.stored_to_current.items() if cur == path]:
        if stored != path:
            overrides.pop(stored, None)  # the same nodule edited earlier under another number
    held = overrides.get(path)
    parts = nodule_path_parts(path)
    if held is not None and parts is not None and resolved.stored_to_current.get(path) != path:
        taken = [p[0] for k in overrides if (p := nodule_path_parts(k)) is not None]
        spare = max([SPARE_NODULE_KEY - 1, *taken]) + 1
        overrides[f"nodules.{spare}.{parts[1]}"] = held
    overrides[path] = value


def anchor_for(
    path: str,
    extraction: ExtractionResult,
    resolved: ResolvedOverrides,
    expected: str | None = None,
) -> str | None:
    """Anchor of the nodule a path points at now; None for fields outside nodules.

    Args:
        path: Field path as the client sent it.
        extraction: Extraction of the current transcript.
        resolved: Physician values as they apply now.
        expected: Anchor of the nodule the client showed under this path, if it sent one.

    Raises:
        NoduleMovedError: ``expected`` is given and the path now names another nodule, or
            no nodule at all (the client's numbers are out of date).
        InvalidFieldError: No nodule has this number and the client sent no anchor.
    """
    parts = nodule_path_parts(path)
    if parts is None:
        return None
    nid = parts[0]
    anchor: str | None = None
    if nid in extraction.nodule_anchors:
        anchor = extraction.nodule_anchors[nid]
    else:
        added = resolved.effective.get(f"nodules.{nid}._added")
        if added is not None and added.value is True:
            anchor = manual_anchor(nid)
    if expected is not None and anchor != expected:
        raise NoduleMovedError(
            f"{path} no longer names the nodule shown to the client",
            {"path": path, "expected": expected, "current": anchor},
        )
    if anchor is None:
        raise InvalidFieldError(f"Nodule {nid} not found", {"path": path})
    return anchor


def _parse_at(at: str) -> datetime:
    parsed = datetime.fromisoformat(at)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def bind_legacy_overrides(
    report: StoredReport, extraction: ExtractionResult, events: Callable[[], list[ReportEvent]]
) -> None:
    """Give anchors to nodule values saved before anchors existed, only where provable.

    Appending a segment never renumbers nodules, so a value saved after the last edit or
    deletion of a segment still points at the nodule its number names now. Otherwise the
    nodule it was meant for is unknown: the value is kept but no longer used. Nodules added
    by hand keep their id. Finalized reports are left exactly as they were signed.
    """
    overrides = report.state.overrides
    legacy = [
        (path, parts, ov)
        for path, ov in overrides.items()
        if ov.anchor is None and (parts := nodule_path_parts(path)) is not None
    ]
    if not legacy:
        return
    changes = [e.at for e in events() if e.kind in _RENUMBERING_EVENTS]
    anchors = extraction.nodule_anchors
    for path, (nid, _key), ov in legacy:
        manual = overrides.get(f"nodules.{nid}._added")
        if nid not in anchors and manual is not None and manual.value is True:
            anchor = manual_anchor(nid)
        # equal times count as "after": the clock is coarse (about 15 ms on Windows), so a
        # deletion logged right after the value can carry the same timestamp
        elif nid in anchors and not any(at >= _parse_at(ov.at) for at in changes):
            anchor = anchors[nid]
        else:
            anchor = _UNVERIFIED_ANCHOR
        overrides[path] = ov.model_copy(update={"anchor": anchor})


def orphan_issues(
    system: RadsSystem, overrides: dict[str, Override], orphaned: list[str]
) -> list[Issue]:
    """One non-blocking reminder per physician value whose nodule left the transcript."""
    out = []
    for path in orphaned:
        parts = nodule_path_parts(path)
        if parts is None or parts[1].startswith("_"):
            continue  # an added / removed flag means nothing without its nodule
        value = system.describe(path, overrides[path].value)
        out.append(orphaned_override_issue(path, system.label(path), value))
    return out
