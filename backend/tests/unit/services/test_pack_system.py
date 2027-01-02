"""``PackSystem``: templates it refuses, and the findings column of every pack with a report."""

from pathlib import Path
from typing import Any

import pytest

from app.core.errors import TemplateInvalidError
from app.domain.common.pack_layout import pack_definitions
from app.domain.common.pack_report import EXAM_CATEGORY
from app.forms import pack_ontology
from app.forms.fields import FieldKind
from app.forms.report import pack_report
from app.schemas.templates import TemplateWrite
from tests.contract.fake_rads import FAKE_FORM_ID, FakeSystem
from tests.unit.forms.test_pack_report_block import FORMS

FIXTURES = Path(__file__).parents[2] / "fixtures" / "forms"
SYSTEM = FakeSystem(FIXTURES, FAKE_FORM_ID)
ORGAN = {"type": "section", "id": "organ", "title": "Organ"}
LESIONS = {"type": "lesions", "title": "Lesion"}


def body(*blocks: dict[str, Any], **more: Any) -> TemplateWrite:
    return TemplateWrite(name="A", form_id=FAKE_FORM_ID, technique="", blocks=list(blocks), **more)


def test_a_physicians_template_keeps_every_block_in_any_order() -> None:
    free = {"type": "custom", "title": "Ghi chú", "text": "x"}
    made = SYSTEM.custom_template("t", body(LESIONS, free, {**ORGAN, "enabled": False}))
    assert [b.type.value for b in made.blocks] == ["lesions", "custom", "section"]


@pytest.mark.parametrize(
    "refused",
    [
        body(ORGAN),
        body(LESIONS),
        body(ORGAN, ORGAN, LESIONS),
        body(ORGAN, LESIONS, {**ORGAN, "id": "other"}),
        body(ORGAN, LESIONS, {"type": "lobe", "title": "Thùy"}),
        body(ORGAN, LESIONS, phrases={"unknown": "x"}),
    ],
)
def test_a_template_that_could_lose_a_finding_is_refused(refused: TemplateWrite) -> None:
    with pytest.raises(TemplateInvalidError):
        SYSTEM.custom_template("t", refused)


def test_values_are_described_with_the_labels_of_the_pack() -> None:
    assert SYSTEM.describe("nodules.1.risk", "high") == "high"
    assert SYSTEM.describe("nodules.1.size", {"long_mm": 5.5, "short_mm": None}) == "5.5 mm"
    assert SYSTEM.describe("nodules.1.risk", None) != "None"
    assert SYSTEM.label("nodules.1") == "Lesion"


@pytest.mark.parametrize("form", FORMS)
def test_the_findings_column_shows_every_field_once(form: str) -> None:
    onto, _ = pack_ontology("data/forms", form)
    out = pack_definitions(onto, pack_report(onto), "X-RADS", {})
    sections = out["layout"]["sections"]
    rows = [s.get("def_prefix", "") + r["path"] for s in sections for r in s["rows"]]
    assert sorted([*rows, *({EXAM_CATEGORY} & set(onto.fields))]) == sorted(onto.fields)
    prefixes = [p for s in sections for p in s.get("prefixes", [])]
    assert len(prefixes) == len(set(prefixes))  # a path opens one tab
    for key, spec in onto.fields.items():
        defined = out["fields"][key]
        assert ("axes" in defined) == (spec.kind is FieldKind.DIMS)
        assert bool(defined["options"]) == (spec.kind in (FieldKind.CHOICE, FieldKind.MULTI))
    assert set(out["default_phrases"]) == set(out["default_labels"]) > {"conclusion_none"}
    codes = [c["code"] for c in out["result"]["categories"]]
    assert codes == [c.code for c in onto.categories()]
