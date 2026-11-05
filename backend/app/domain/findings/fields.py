"""Field registry and the merge of suggestions with physician overrides.

Paths: ``gland.<key>``, ``nodules.<id>.<key>``, ``lymph.<side>.<key>``, ``comparison``,
``postop.<key>``, ``impression``. Nodules are numbered in dictation order; a physician can
add (``nodules.<id>._added``) or remove (``nodules.<id>._removed``) one.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from app.domain.dictation.extraction import ExtractionResult
from app.messages.vi import OPTION_LABELS
from app.ontology import FieldKind, get_ontology
from app.schemas.findings import FieldState, FieldStatus, FieldValue, Override


@dataclass(frozen=True)
class FieldSpec:
    """Shape of one field; kind, ACR category and options come from the ontology."""

    key: str
    kind: FieldKind
    acr_category: str | None = None

    @property
    def options(self) -> tuple[str, ...]:
        """Allowed values for choice fields."""
        return tuple(OPTION_LABELS.get(self.key, {}))


def _spec(key: str) -> FieldSpec:
    field = get_ontology().field(key)
    return FieldSpec(key, field.kind, field.acr_category)


GLAND_FIELDS = {
    key: _spec(key)
    for key in (
        "gland.right_lobe",
        "gland.left_lobe",
        "gland.isthmus_thickness",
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
_DIM_KEYS = ("length_mm", "width_mm", "ap_mm")


def spec_for(path: str) -> FieldSpec | None:
    """Registry entry for a concrete path."""
    m = _NODULE_PATH.match(path)
    if m:
        return NODULE_FIELDS.get(m.group(2))
    return GLAND_FIELDS.get(path) or OTHER_FIELDS.get(path)


def is_valid_value(path: str, value: FieldValue) -> bool:
    """Whether a physician value fits the field (None = marked not determinable)."""
    m = _NODULE_PATH.match(path)
    if m and m.group(2) in ("_added", "_removed"):
        return isinstance(value, bool)
    spec = spec_for(path)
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
            and set(value) <= set(_DIM_KEYS)
            and all(
                v is None or (isinstance(v, int | float) and 0 < v < 1000) for v in value.values()
            )
        )
    if spec.kind is FieldKind.NUMBER:
        return isinstance(value, int | float) and not isinstance(value, bool) and 0 < value < 1000
    if spec.kind is FieldKind.FLAG:
        return isinstance(value, bool | str)
    return isinstance(value, str)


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


def all_paths(ids: list[int]) -> list[str]:
    """Every field path of a case with the given nodules."""
    paths = [*GLAND_FIELDS, *OTHER_FIELDS]
    for nid in ids:
        paths.extend(f"nodules.{nid}.{key}" for key in NODULE_FIELDS)
    return paths


def merge(
    extraction: ExtractionResult, overrides: Mapping[str, Override]
) -> tuple[dict[str, FieldState], list[int]]:
    """Effective value per field: physician override, else suggestion, else missing."""
    ids = nodule_ids(extraction, overrides)
    states: dict[str, FieldState] = {}
    for path in all_paths(ids):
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
            )
        else:
            states[path] = FieldState(path=path, value=None, status=FieldStatus.MISSING)
    return states, ids
