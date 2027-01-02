"""The ``report`` block of every pack that has one: every field has one place in the report."""

from pathlib import Path
from typing import Any

import pytest

from app.forms import pack_ontology
from app.forms.ontology import PackOntologyError, parse_pack_ontology
from app.forms.report import CLINICAL_DIAGNOSIS, pack_report

FORMS = sorted(
    p.parent.name
    for p in Path("data/forms").glob("*/ontology.yaml")
    if "\nreport:\n" in p.read_text(encoding="utf-8")
)
RAW: dict[str, Any] = {
    "ontology_version": "0.1",
    "extraction_schema_version": "0.1",
    "standard": {"rules_version": "x", "source": "x"},
    "fields": {
        "exam.clinical_diagnosis": {"label": "d", "kind": "text"},
        "exam.prior": {"label": "p", "kind": "text"},
        "organ.status": {"label": "s", "kind": "text"},
        "nodule.size": {"label": "z", "kind": "dims"},
        "nodule.physician_category": {"label": "c", "kind": "text"},
        "impression.category": {"label": "c", "kind": "text"},
    },
    "report": {
        "lesion_name": "Lesion",
        "sections": {"organ": {"title": "Organ", "normal": "n", "fields": ["organ.status"]}},
        "lesion_lines": [["nodule.size"]],
        "conclusion": {"none": "nothing"},
    },
}


def block(**change: Any) -> Any:
    return parse_pack_ontology({**RAW, "report": {**RAW["report"], **change}})


def test_the_report_block_packs_are_found() -> None:
    assert "pirads-2-1" in FORMS


@pytest.mark.parametrize("form", FORMS)
def test_a_pack_with_a_report_places_every_field(form: str) -> None:
    onto, _ = pack_ontology("data/forms", form)
    report = pack_report(onto)
    assert all(s.normal is None or s.normal.endswith(".") for s in report.sections.values())
    for (
        key,
        section,
    ) in report.sections.items():  # a normal sentence belongs to a field that can be normal
        can = any(v.benign for f in section.fields for v in onto.values_of(f).values())
        assert can or section.normal is None, key
    statement = report.conclusion.statement
    assert statement and any(v.benign for v in onto.values_of(statement).values())
    assert all(
        onto.fields[f].kind.value in ("choice", "multi", "dims") for f in report.conclusion.lesion
    )


def test_the_clinical_diagnosis_is_a_field_of_every_pack() -> None:
    fields = {k: v for k, v in RAW["fields"].items() if k != CLINICAL_DIAGNOSIS}
    with pytest.raises(PackOntologyError, match="unknown fields"):
        pack_report(parse_pack_ontology({**RAW, "fields": fields}))


def test_exam_fields_without_a_place_are_the_history() -> None:
    onto = block()
    assert pack_report(onto).history(onto) == ["exam.prior"]
    onto = block(technique=["exam.prior"])
    assert pack_report(onto).history(onto) == []
    assert CLINICAL_DIAGNOSIS in onto.fields  # printed from the order


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"sections": {}}, "never prints"),
        ({"lesion_lines": [["nodule.size"], ["nodule.size"]]}, "printed twice"),
        ({"technique": ["exam.nothing"]}, "unknown fields"),
        ({"conclusion": {"none": "n", "statement": "organ.nothing"}}, "unknown fields"),
        ({"technique_instead": {"exam.prior": {"values": ["x"], "lead": "L"}}}, "technique"),
        ({"surprise": 1}, "invalid"),
        (
            {
                "sections": {
                    "organ": {
                        "title": "Organ",
                        "fields": ["organ.status"],
                        "lesions": {"nodule.size": ["right"]},
                    }
                }
            },
            "unknown place",
        ),
        (
            {
                "sections": {
                    "organ": {
                        "title": "Organ",
                        "fields": ["organ.status"],
                        "not_examined": {"nodule.size": ["right"]},
                    }
                }
            },
            "unknown exam",
        ),
    ],
)
def test_a_report_that_would_lose_a_field_stops_the_start(
    change: dict[str, Any], message: str
) -> None:
    with pytest.raises(PackOntologyError, match=message):
        pack_report(block(**change))


def test_an_organ_is_left_out_by_the_exam_never_by_one_lesion() -> None:
    _, raw = pack_ontology("data/forms", "orads-us-2022")
    sections = raw["report"]["sections"]
    organ = {**sections["endometrium"], "not_examined": {"nodule.side": ["right"]}}
    report = {**raw["report"], "sections": {**sections, "endometrium": organ}}
    with pytest.raises(PackOntologyError, match="unknown exam"):
        pack_report(parse_pack_ontology({**raw, "report": report}))


@pytest.mark.parametrize(
    "against",
    [
        {"exam.nothing": ["cirrhosis"]},
        {"exam.risk": ["cirrhose"]},
        {"exam.risk": []},
        {"nodule.size": ["large"]},
    ],
)
def test_what_rules_a_default_out_is_a_value_of_the_pack(against: dict[str, list[str]]) -> None:
    """A wrong name would let the sentence be printed, and nobody would notice."""
    _, raw = pack_ontology("data/forms", "lirads-ctmr-2018")
    sections = raw["report"]["sections"]
    organ = {**sections["liver"], "no_default": against}
    report = {**raw["report"], "sections": {**sections, "liver": organ}}
    with pytest.raises(PackOntologyError, match="unknown value against the default"):
        pack_report(parse_pack_ontology({**raw, "report": report}))
