"""The findings-column layout names only registry fields, and shows every field it should."""

from typing import Any

from app.domain.findings.fields import GLAND_FIELDS, NODULE_FIELDS, OTHER_FIELDS
from app.domain.findings.layout import HIDDEN_FIELDS, TIRADS_LAYOUT, unit_of

SECTIONS: list[dict[str, Any]] = TIRADS_LAYOUT["sections"]


def _key(section: dict[str, Any], path: str) -> str:
    """Field-definition key of a row path (lesion rows are relative to the lesion)."""
    return f"{section['def_prefix']}{path}" if section.get("repeat") else path


def _known(key: str) -> bool:
    if key.startswith("nodule."):
        return key.removeprefix("nodule.") in NODULE_FIELDS
    return key in GLAND_FIELDS or key in OTHER_FIELDS


def _condition_paths(row: dict[str, Any]) -> list[str]:
    paths = []
    for cond in row.get("show_if", []):
        assert len(cond) == 1, cond
        kind, arg = next(iter(cond.items()))
        assert kind in ("has_value", "template_kind", "equals"), kind
        if kind == "has_value":
            paths.append(arg)
        elif kind == "equals":
            paths.append(arg["path"])
    return paths


def _shown() -> set[str]:
    keys = set()
    for s in SECTIONS:
        for rows in (s["rows"], s.get("non_mass", {}).get("rows", [])):
            keys |= {_key(s, r["path"]) for r in rows}
        if "impression" in s:
            keys.add(s["impression"]["path"])
    return keys


def test_every_row_and_condition_names_a_registry_field() -> None:
    for s in SECTIONS:
        for rows in (s["rows"], s.get("non_mass", {}).get("rows", [])):
            for row in rows:
                assert _known(_key(s, row["path"])), row
                for path in _condition_paths(row):
                    assert _known(_key(s, path)), (row, path)


def test_every_registry_field_is_shown_or_listed_as_hidden() -> None:
    registry = {*GLAND_FIELDS, *OTHER_FIELDS, *(f"nodule.{k}" for k in NODULE_FIELDS)}
    shown = _shown()
    assert registry - shown == HIDDEN_FIELDS
    assert not shown & HIDDEN_FIELDS


def test_section_ids_and_prefixes_are_distinct() -> None:
    ids = [s["id"] for s in SECTIONS]
    assert len(ids) == len(set(ids))
    prefixes = [p for s in SECTIONS for p in s.get("prefixes", [])]
    assert len(prefixes) == len(set(prefixes))
    assert [s for s in SECTIONS if s.get("repeat")] == [SECTIONS[1]]


def test_score_categories_are_the_acr_categories_of_nodule_fields() -> None:
    cats = {spec.acr_category for spec in NODULE_FIELDS.values() if spec.acr_category}
    assert [c["key"] for c in TIRADS_LAYOUT["score_categories"]] == [
        "composition",
        "echogenicity",
        "shape",
        "margin",
        "echogenic_foci",
    ]
    assert {c["key"] for c in TIRADS_LAYOUT["score_categories"]} == cats


def test_units_follow_the_machine() -> None:
    assert unit_of("gland.right_lobe_volume", "number") == "ml"
    assert unit_of("nodule.volume", "number") == "ml"
    assert unit_of("gland.isthmus_thickness_mm", "number") == "mm"
    assert unit_of("nodule.size", "dims") == "mm"
    assert unit_of("nodule.margin", "choice") is None
