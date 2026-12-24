"""Field registry and the merge of suggestions with physician overrides.

Paths: ``gland.<key>``, ``nodules.<id>.<key>``, ``lymph.<side>.<key>``, ``comparison``,
``postop.<key>``, ``impression``. Dictated nodules are numbered 1, 2, ... in dictation order,
re-issued on every read; a physician can add (``nodules.<id>._added``, ids from 1000) or
remove (``nodules.<id>._removed``) one. Physician values on a nodule carry the nodule's anchor
and are re-keyed to wherever that nodule is numbered now (``resolve_overrides``).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypeGuard

from app.domain.common.registry import FieldRegistry, FieldSpec
from app.domain.tirads.dictation.extraction import ExtractionResult
from app.forms.tirads import FieldKind, get_ontology
from app.schemas.findings import FieldState, FieldStatus, FieldValue, Override
from app.schemas.forms import TIRADS_FORM_ID


def _spec(key: str) -> FieldSpec:
    field = get_ontology().field(key)
    return FieldSpec(key, field.kind, field.acr_category)


GLAND_FIELDS = {
    key: _spec(key)
    for key in (
        "gland.right_lobe",
        "gland.left_lobe",
        "gland.right_lobe_volume",
        "gland.left_lobe_volume",
        "gland.isthmus_thickness_mm",
        "gland.echotexture",
        "gland.vascularity",
        "gland.mobility",
    )
}
NODULE_FIELDS = {
    key: _spec(f"nodule.{key}")
    for key in (
        "kind",
        "lobe",
        "segment",
        "detail",
        "size",
        "volume",
        "composition",
        "predominant",
        "echogenicity",
        "shape",
        "margin",
        "definition",
        "echogenic_foci",
        "foci_unspecified",
        "physician_tirads",
        "other_description",
    )
}
# concrete path -> ontology field (lymph fields are the same field on each side)
OTHER_FIELDS = {
    path: _spec(key)
    for path, key in (
        ("lymph.right.status", "lymph.status"),
        ("lymph.right.description", "lymph.description"),
        ("lymph.left.status", "lymph.status"),
        ("lymph.left.description", "lymph.description"),
        ("lymph.unsided.description", "lymph.description"),
        ("comparison", "comparison"),
        ("postop.procedure", "postop.procedure"),
        ("postop.remnant", "postop.remnant"),
        ("postop.bed", "postop.bed"),
        ("impression", "impression"),
    )
}
_NODULE_PATH = re.compile(r"^nodules\.(\d+)\.(\w+)$")
MANUAL_ANCHOR_PREFIX = "manual:"
_DIM_KEYS = ("length_mm", "width_mm", "ap_mm")
# the default registry of every function below: TI-RADS, as it was before forms existed
TIRADS_REGISTRY = FieldRegistry(
    form_id=TIRADS_FORM_ID,
    report={**GLAND_FIELDS, **OTHER_FIELDS},
    lesion=NODULE_FIELDS,
    dim_keys=_DIM_KEYS,
)


def spec_for(path: str, registry: FieldRegistry | None = None) -> FieldSpec | None:
    """Registry entry for a concrete path (TI-RADS unless another registry is given)."""
    registry = registry or TIRADS_REGISTRY
    m = _NODULE_PATH.match(path)
    if m:
        return registry.lesion.get(m.group(2))
    return registry.report.get(path)


def is_valid_value(path: str, value: FieldValue, registry: FieldRegistry | None = None) -> bool:
    """Whether a physician value fits the field (None = marked not determinable)."""
    registry = registry or TIRADS_REGISTRY
    m = _NODULE_PATH.match(path)
    if m and m.group(2) in ("_added", "_removed"):
        return isinstance(value, bool)
    spec = spec_for(path, registry)
    if spec is None:
        return False
    if value is None:
        return True
    if spec.kind is FieldKind.CHOICE:
        return isinstance(value, str) and value in spec.options
    if spec.kind is FieldKind.MULTI:
        return isinstance(value, list) and bool(value) and all(v in spec.options for v in value)
    if spec.kind is FieldKind.DIMS:
        return (
            isinstance(value, dict)
            and set(value) <= set(registry.dim_keys)
            and all(
                v is None or (_is_number(v) and registry.numbers.contains(v))
                for v in value.values()
            )
        )
    if spec.kind is FieldKind.NUMBER:
        return _is_number(value) and registry.numbers.contains(value)
    if spec.kind is FieldKind.FLAG:
        return isinstance(value, bool | str)
    return isinstance(value, str)


def _is_number(value: object) -> TypeGuard[float]:
    return isinstance(value, int | float) and not isinstance(value, bool)


def nodule_path_parts(path: str) -> tuple[int, str] | None:
    """(nodule id, field key) of a ``nodules.<id>.<key>`` path, else None."""
    m = _NODULE_PATH.match(path)
    return (int(m.group(1)), m.group(2)) if m else None


def manual_anchor(nid: int) -> str:
    """Anchor of a nodule the physician added by hand (its id is its identity)."""
    return f"{MANUAL_ANCHOR_PREFIX}{nid}"


@dataclass(frozen=True)
class ResolvedOverrides:
    """Physician values keyed by where their nodule is numbered now.

    Attributes:
        effective: Current path -> override, as the scoring and the report must see them.
        stored_to_current: Stored path -> current path, for every override that applies.
        orphaned: Stored paths whose nodule is no longer in the transcript; their values are
            kept in storage but never used.
    """

    effective: dict[str, Override]
    stored_to_current: dict[str, str]
    orphaned: list[str]


def resolve_overrides(
    overrides: Mapping[str, Override], anchors: Mapping[int, str]
) -> ResolvedOverrides:
    """Re-key physician values on nodules by anchor instead of by the number in their path.

    A value is never moved to another nodule by position: if no current nodule has its anchor,
    it is orphaned. Values without an anchor (saved before anchors existed, or on a finalized
    report) keep their stored path.

    Args:
        overrides: Stored physician values.
        anchors: Current nodule id -> anchor, from the extraction.

    Returns:
        The values that apply, by current path, and the orphaned ones.
    """
    by_anchor = {anchor: nid for nid, anchor in anchors.items()}
    effective: dict[str, Override] = {}
    stored_to_current: dict[str, str] = {}
    orphaned: list[str] = []
    for path, ov in overrides.items():
        parts = nodule_path_parts(path)
        if parts is None or ov.anchor is None:
            target: str | None = path
        elif ov.anchor.startswith(MANUAL_ANCHOR_PREFIX):
            target = f"nodules.{ov.anchor.removeprefix(MANUAL_ANCHOR_PREFIX)}.{parts[1]}"
        else:
            nid = by_anchor.get(ov.anchor)
            target = None if nid is None else f"nodules.{nid}.{parts[1]}"
        if target is None:
            orphaned.append(path)
            continue
        stored_to_current[path] = target
        current = effective.get(target)
        # the same nodule edited under two numbers over time: the later decision wins
        if current is None or ov.at >= current.at:
            effective[target] = ov
    return ResolvedOverrides(effective, stored_to_current, orphaned)


def nodule_ids(extraction: ExtractionResult, overrides: Mapping[str, Override]) -> list[int]:
    """Extracted nodules plus physician-added ones, minus removed ones."""
    ids = set(extraction.nodule_ids)
    removed: set[int] = set()
    for path, ov in overrides.items():
        m = _NODULE_PATH.match(path)
        if not m:
            continue
        nid = int(m.group(1))
        if m.group(2) == "_removed" and ov.value is True:
            removed.add(nid)
        elif m.group(2) != "_removed":
            ids.add(nid)
    return sorted(ids - removed)


def all_paths(ids: list[int], registry: FieldRegistry | None = None) -> list[str]:
    """Every field path of a case with the given nodules."""
    registry = registry or TIRADS_REGISTRY
    paths = list(registry.report)
    for nid in ids:
        paths.extend(f"nodules.{nid}.{key}" for key in registry.lesion)
    return paths


def merge(
    extraction: ExtractionResult,
    overrides: Mapping[str, Override],
    registry: FieldRegistry | None = None,
) -> tuple[dict[str, FieldState], list[int]]:
    """Effective value per field: physician override, else suggestion, else missing."""
    ids = nodule_ids(extraction, overrides)
    states: dict[str, FieldState] = {}
    for path in all_paths(ids, registry):
        sug = extraction.suggestions.get(path)
        ov = overrides.get(path)
        if ov is not None:
            status = FieldStatus.UNKNOWN if ov.value is None else FieldStatus.CONFIRMED
            states[path] = FieldState(
                path=path,
                value=ov.value,
                status=status,
                suggestion=sug.value if sug else None,
                evidence=sug.evidence if sug else None,
                overridden=sug is not None and sug.value != ov.value,
            )
        elif sug is not None:
            states[path] = FieldState(
                path=path,
                value=sug.value,
                status=FieldStatus.SUGGESTED,
                suggestion=sug.value,
                evidence=sug.evidence,
                alternative=sug.alternative,
            )
        else:
            states[path] = FieldState(path=path, value=None, status=FieldStatus.MISSING)
    return states, ids
