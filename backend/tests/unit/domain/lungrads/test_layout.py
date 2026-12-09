"""The Lung-RADS findings column names only Lung-RADS fields and shows every one of them."""

from typing import Any

from app.domain.lungrads.layout import (
    CATEGORY_PATH,
    HIDDEN_FIELDS,
    LUNGRADS_LAYOUT,
    S_PATH,
    unit_of,
)
from app.forms import LUNGRADS_FORM_ID, pack_ontology

SECTIONS: list[dict[str, Any]] = LUNGRADS_LAYOUT["sections"]
FIELDS = set(pack_ontology("data/forms", LUNGRADS_FORM_ID)[0].fields)


def _key(section: dict[str, Any], path: str) -> str:
    return f"{section['def_prefix']}{path}" if section.get("repeat") else path


def _paths(row: dict[str, Any]) -> list[str]:
    out = [row["path"]]
    for cond in row.get("show_if", []):
        (kind, arg), *_ = cond.items()
        assert kind in ("has_value", "equals"), kind
        out.append(arg if kind == "has_value" else arg["path"])
    return out


def test_every_row_and_condition_names_a_pack_field() -> None:
    for s in SECTIONS:
        for row in s["rows"]:
            for path in _paths(row):
                assert _key(s, path) in FIELDS, (s["id"], path)


def test_every_pack_field_is_shown_or_listed_as_hidden() -> None:
    shown = {_key(s, r["path"]) for s in SECTIONS for r in s["rows"]}
    assert FIELDS - shown == HIDDEN_FIELDS
    assert not shown & HIDDEN_FIELDS


def test_the_sections_follow_the_department_report() -> None:
    assert [s["id"] for s in SECTIONS] == [
        "exam",
        "lungs",
        "lesion",
        "airway_cyst",
        "extrapulmonary",
        "conclusion",
    ]
    assert [s["id"] for s in SECTIONS if s.get("repeat") == "nodules"] == ["lesion"]
    assert LUNGRADS_LAYOUT["score_categories"] == []
    prefixes = [p for s in SECTIONS for p in s.get("prefixes", [])]
    assert len(prefixes) == len(set(prefixes))


def test_the_category_and_s_are_pack_fields() -> None:
    assert CATEGORY_PATH in FIELDS and S_PATH in FIELDS


def test_units_follow_the_field_key() -> None:
    assert unit_of("nodule.mean_diameter_mm", "number") == "mm"
    assert unit_of("nodule.volume_mm3", "number") == "mm³"
    assert unit_of("exam.dlp_mgy_cm", "number") == "mGy.cm"
    assert unit_of("exam.pack_years", "number") is None
    assert unit_of("nodule.size", "dims") == "mm"
    assert unit_of("nodule.attenuation", "choice") is None
