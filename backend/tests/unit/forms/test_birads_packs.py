"""The BI-RADS packs: complete, consistent, in the words of v2025, and without a decision table."""

from pathlib import Path
from typing import Any

import pytest

from app.core.config import Settings
from app.domain.common.constraints import constraint_issues
from app.forms import load_form_packs, pack_ontology
from app.forms.extraction import system_prompt
from app.forms.fields import FieldKind
from app.forms.keyterms import pack_keyterms
from app.forms.ontology import PackOntology
from app.schemas.findings import FieldState, FieldStatus

FORMS = sorted(p.name for p in Path("data/forms").glob("birads-*"))
CODES = ["0", "1", "2", "3", "4", "4A", "4B", "4C", "5", "6"]
Pack = tuple[PackOntology, dict[str, Any]]


@pytest.fixture(params=FORMS)
def pack(request: pytest.FixtureRequest) -> Pack:
    return pack_ontology("data/forms", request.param)


@pytest.mark.parametrize("form", FORMS)
def test_it_is_a_draft_that_nothing_offers_by_default(form: str) -> None:
    loaded, (onto, _) = (
        load_form_packs("data/forms", [form]).default,
        pack_ontology("data/forms", form),
    )
    assert loaded.version.endswith("-draft") and onto.ontology_version.endswith("-draft")
    assert form not in Settings(_env_file=None).forms
    assert not [f for f in onto.fields.values() if "patterns" in (f.model_extra or {})]


def test_the_physician_chooses_the_category_and_nothing_computes_one(pack: Pack) -> None:
    onto, raw = pack
    assert set(raw["assessment"]) == {"categories"}
    assert [c.code for c in onto.categories()] == CODES
    assert all(c.management for c in onto.categories())
    assert "nodule.physician_category" not in onto.fields
    for side in ("right", "left"):  # the same codes, printed with their name
        values = onto.values_of(f"breast_{side}.category")
        assert {code: f"BI-RADS {code}" for code in CODES} == {
            k: v.report for k, v in values.items()
        }


def test_every_value_is_text_and_explained(pack: Pack) -> None:
    onto, raw = pack
    for key, spec in onto.fields.items():
        values = onto.values_of(key)
        assert all(isinstance(v, str) for v in raw["fields"][key].get("values", {})), key
        assert bool(values) == (spec.kind in (FieldKind.CHOICE, FieldKind.MULTI)), key
        for value, v in values.items():
            assert v.say or spec.values_from or value == "other", f"{key}={value}"
    assert len(pack_keyterms(onto)) > 30


def test_constraints_name_fields_and_values_that_exist(pack: Pack) -> None:
    onto, raw = pack
    for row in raw["constraints"]:
        assert row["source"], row["id"]
        for key, allowed in {**row["if"], **row["forbid"], **row.get("unless", {})}.items():
            named = [] if allowed == {"not": []} else allowed
            assert key in onto.fields and set(named) <= set(onto.values_of(key)), row["id"]


def test_the_report_places_every_finding_once(pack: Pack) -> None:
    onto, raw = pack
    report = raw["report"]
    placed = [f for s in report["sections"].values() for f in s["fields"]]
    placed += [f for line in report["lesion_lines"] for f in line]
    assert len(placed) == len(set(placed))
    exam = {k for k in onto.fields if k.startswith(("exam.", "impression."))}
    assert set(placed) | exam | {report["conclusion"]["statement"]} == set(onto.fields)
    assert set(report["conclusion"]["lesion"]) <= set(placed)
    for name, section in report["sections"].items():
        normal = any(v.benign for f in section["fields"] for v in onto.values_of(f).values())
        assert not section.get("normal") or normal, name


def test_ultrasound_has_the_terms_of_v2025() -> None:
    onto, _ = pack_ontology("data/forms", "birads-us-2025")

    def terms(key: str) -> list[str | None]:
        return [v.acr for v in onto.values_of(key).values()]

    assert terms("nodule.shape") == ["Oval", "Lobulated", "Round", "Irregular"]
    assert terms("nodule.posterior") == ["No posterior features", "Enhancement", "Shadowing"]
    assert "Non-mass lesion" in terms("nodule.type")
    assert {"Echogenic pseudocapsule", "Echogenic rind"} <= set(terms("nodule.associated"))


def test_mammography_has_no_term_that_v2025_dropped() -> None:
    onto, _ = pack_ontology("data/forms", "birads-mg-2025")
    dropped = ("popcorn", "dystrophic", "punctate", "milk", "microlobulated", "developing")
    for key in onto.fields:
        for value, v in onto.values_of(key).items():
            assert not [w for w in dropped if w in f"{value} {v.acr}".lower()], f"{key}={value}"

    # the prompt still knows where a physician's old word belongs
    def notes(key: str) -> str:
        prompt = onto.fields[key].prompt
        return " ".join(prompt.notes) if prompt else ""

    margin, benign = notes("nodule.margin"), notes("nodule.calcification_benign")
    assert "indistinct" in margin
    assert all(f"-> {value}" in benign for value in ("coarse", "round", "layering"))
    assert list(onto.values_of("tissue.density")) == ["A", "B", "C", "D"]


def test_the_technique_does_not_say_which_breasts_were_examined(pack: Pack) -> None:
    onto, raw = pack
    assert "hai bên" not in str(onto.standard.technique_default)
    assert "exam.side" in raw["report"]["technique"]


@pytest.mark.parametrize(
    "calcified",
    [
        {"nodules.1.associated": ["calcifications"]},
        {"nodules.1.calcification_suspicious": "amorphous"},
        {"nodules.1.calcification_benign": ["round"]},
    ],
)
def test_calcifications_of_an_asymmetry_have_a_distribution(calcified: dict[str, Any]) -> None:
    onto, _ = pack_ontology("data/forms", "birads-mg-2025")

    def codes(values: dict[str, Any]) -> list[str]:
        fields = {
            p: FieldState(path=p, value=v, status=FieldStatus.CONFIRMED) for p, v in values.items()
        }
        return [i.code for i in constraint_issues(onto, fields, {1: "Tổn thương 1"})]

    grouped = {"nodules.1.type": "focal_asymmetry", "nodules.1.distribution": "grouped"}
    assert codes(grouped) == ["DISTRIBUTION_WITHOUT_CALCIFICATION"]
    assert codes({**grouped, **calcified}) == []


def test_what_the_reader_must_know_is_in_the_prompt(pack: Pack) -> None:
    """A `description` is for people; only values, `say` and `prompt.notes` reach the model."""
    onto, _ = pack
    assert not [key for key, spec in onto.fields.items() if spec.description]
    lines = system_prompt(onto, "{{exam_fields}}{{nodule_fields}}")
    assert "không tự chọn 4A, 4B hay 4C" in lines
