"""The PI-RADS pack: complete, consistent with itself, and every cell of the ACR tables once."""

import itertools

import pytest

from app.core.config import Settings
from app.forms import load_form_packs, pack_ontology
from app.forms.fields import FieldKind

FORM = "pirads-2-1"
ONTO, RAW = pack_ontology("data/forms", FORM)
RULES = RAW["assessment"]["rules"]


def test_it_is_a_draft_that_nothing_offers_by_default() -> None:
    pack = load_form_packs("data/forms", [FORM]).default
    assert pack.version.endswith("-draft") and ONTO.ontology_version.endswith("-draft")
    assert FORM not in Settings(_env_file=None).forms
    assert not [f for f in ONTO.fields.values() if "patterns" in (f.model_extra or {})]


def test_the_categories_are_those_of_the_standard_without_management() -> None:
    assert [c.code for c in ONTO.categories()] == ["1", "2", "3", "4", "5"]
    assert not any(c.management for c in ONTO.categories())  # v2.1 gives none (p. 10)


def test_every_value_is_text_and_explained() -> None:
    for key, spec in ONTO.fields.items():
        values = ONTO.values_of(key)
        assert all(isinstance(v, str) for v in RAW["fields"][key].get("values", {})), key
        assert bool(values) == (spec.kind in (FieldKind.CHOICE, FieldKind.MULTI)), key
        for value, v in values.items():
            # the LLM needs a phrase, or a note on how the value is read
            said = v.say or spec.prompt or spec.values_from
            assert said or value in ("other", "abnormal"), f"{key}={value}"


def test_rules_and_constraints_name_fields_and_values_that_exist() -> None:
    rows = [*RULES, *RAW["assessment"]["no_category"], *RAW["constraints"]]
    assert len({r["id"] for r in rows}) == len(rows)
    for row in rows:
        assert row["source"], row["id"]
        named = {**row.get("when", {}), **row.get("if", {}), **row.get("forbid", {})}
        for key, allowed in named.items():
            if isinstance(allowed, dict):  # a size against a named threshold
                assert set(allowed.values()) <= set(RAW["thresholds"]), row["id"]
            else:
                assert set(allowed) <= set(ONTO.values_of(key)), row["id"]


def test_the_report_places_every_finding_once() -> None:
    report = RAW["report"]
    placed = [f for s in report["sections"].values() for f in s["fields"]]
    placed += [f for line in report["lesion_lines"] for f in line]
    assert len(placed) == len(set(placed))
    # printed elsewhere: history and technique, and the conclusion
    elsewhere = {k for k in ONTO.fields if k.startswith(("exam.", "impression."))}
    elsewhere |= {"prostate.suspicious_lesion", "nodule.physician_category"}
    assert set(placed) | elsewhere == set(ONTO.fields)
    for name, section in report["sections"].items():
        normal = any(v.benign for f in section["fields"] for v in ONTO.values_of(f).values())
        assert not section.get("normal") or normal, name


def table(criteria: str, t2w: str, dwi: str, dce: str) -> list[str]:
    """Categories of the rows that hold for these scores."""
    said = {"nodule.t2w": t2w, "nodule.dwi": dwi, "nodule.dce": dce}
    return [
        r["category"]
        for r in RULES
        if r["criteria"] in (criteria, "any") and all(said[k] in v for k, v in r["when"].items())
    ]


SCORES = ["1", "2", "3", "4", "5"]


@pytest.mark.parametrize("dce", ["negative", "positive", "x"])
def test_the_rows_cover_the_tables_without_overlap(dce: str) -> None:
    for t2w, dwi in itertools.product(SCORES, SCORES):  # p. 11
        peripheral = "4" if (dwi, dce) == ("3", "positive") else dwi
        transition = {("2", "4"): "3", ("2", "5"): "3", ("3", "5"): "4"}.get((t2w, dwi), t2w)
        assert table("peripheral", t2w, dwi, dce) == [peripheral]
        assert table("transition", t2w, dwi, dce) == [transition]
    for t2w, criteria in itertools.product(SCORES, ["peripheral", "transition"]):  # p. 16
        without_dwi = "4" if (t2w, dce) == ("3", "positive") else t2w
        assert table(criteria, t2w, "x", dce) == ([] if dce == "x" else [without_dwi])


def test_t2w_not_evaluable_has_no_table_in_the_transition_zone() -> None:
    assert not [d for d in [*SCORES, "x"] if table("transition", "x", d, "negative")]
