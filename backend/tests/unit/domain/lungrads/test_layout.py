"""The Lung-RADS findings column names only fields of its pack and shows every one of them."""

from typing import Any

import pytest

from app.domain.lungrads.layout import (
    CATEGORY_PATH,
    HIDDEN_FIELDS,
    S_PATH,
    layout_of,
    unit_of,
)
from app.forms import pack_ontology
from tests.unit.domain.lungrads.ontology_data import V2022, V2026

PACKS = pytest.mark.parametrize("form_id", [V2022, V2026])


def fields_of(form_id: str) -> set[str]:
    return set(pack_ontology("data/forms", form_id)[0].fields)


def sections_of(form_id: str) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = layout_of(fields_of(form_id))["sections"]
    return sections


def _key(section: dict[str, Any], path: str) -> str:
    return f"{section['def_prefix']}{path}" if section.get("repeat") else path


def _paths(row: dict[str, Any]) -> list[str]:
    out = [row["path"]]
    for cond in row.get("show_if", []):
        (kind, arg), *_ = cond.items()
        assert kind in ("has_value", "equals"), kind
        out.append(arg if kind == "has_value" else arg["path"])
    return out


@PACKS
def test_every_row_and_condition_names_a_pack_field(form_id: str) -> None:
    for s in sections_of(form_id):
        for row in s["rows"]:
            for path in _paths(row):
                assert _key(s, path) in fields_of(form_id), (s["id"], path)


@PACKS
def test_every_pack_field_is_shown_or_listed_as_hidden(form_id: str) -> None:
    shown = {_key(s, r["path"]) for s in sections_of(form_id) for r in s["rows"]}
    assert fields_of(form_id) - shown == HIDDEN_FIELDS
    assert not shown & HIDDEN_FIELDS


@PACKS
def test_the_sections_follow_the_department_report(form_id: str) -> None:
    sections = sections_of(form_id)
    assert [s["id"] for s in sections] == [
        "exam",
        "lungs",
        "lesion",
        "airway_cyst",
        "extrapulmonary",
        "conclusion",
    ]
    assert [s["id"] for s in sections if s.get("repeat") == "nodules"] == ["lesion"]
    assert layout_of(fields_of(form_id))["score_categories"] == []
    prefixes = [p for s in sections for p in s.get("prefixes", [])]
    assert len(prefixes) == len(set(prefixes))


@PACKS
def test_the_category_and_s_are_pack_fields(form_id: str) -> None:
    assert {CATEGORY_PATH, S_PATH} <= fields_of(form_id)


def test_units_follow_the_field_key() -> None:
    assert unit_of("nodule.mean_diameter_mm", "number") == "mm"
    assert unit_of("nodule.volume_mm3", "number") == "mm³"
    assert unit_of("exam.dlp_mgy_cm", "number") == "mGy.cm"
    assert unit_of("exam.pack_years", "number") is None
    assert unit_of("nodule.size", "dims") == "mm"
    assert unit_of("nodule.attenuation", "choice") is None
