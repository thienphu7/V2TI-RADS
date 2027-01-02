"""The LI-RADS CT/MRI pack: complete, consistent with itself, and every cell of the table once."""

import itertools

import pytest

from app.core.config import Settings
from app.forms import load_form_packs, pack_ontology
from app.forms.fields import FieldKind

FORM = "lirads-ctmr-2018"
ONTO, RAW = pack_ontology("data/forms", FORM)
TABLE = RAW["assessment"]
LIMITS = RAW["thresholds"]


def test_it_is_a_draft_that_nothing_offers_by_default() -> None:
    pack = load_form_packs("data/forms", [FORM]).default
    assert pack.version.endswith("-draft") and ONTO.ontology_version.endswith("-draft")
    assert FORM not in Settings(_env_file=None).forms
    assert not [f for f in ONTO.fields.values() if "patterns" in (f.model_extra or {})]


def test_the_categories_are_those_of_the_standard() -> None:
    codes = [c.code for c in ONTO.categories()]
    assert codes == ["LR-NC", "LR-1", "LR-2", "LR-3", "LR-4", "LR-5", "LR-M", "LR-TIV"]
    assert all(c.management for c in ONTO.categories())
    concern = sorted(TABLE["categories"], key=lambda c: -c["concern"])
    shown = ["LR-TIV", "LR-5", "LR-M", "LR-4", "LR-3", "LR-2", "LR-1", "LR-NC"]
    assert [c["code"] for c in concern] == shown


def test_every_value_is_text_and_explained() -> None:
    for key, spec in ONTO.fields.items():
        values = ONTO.values_of(key)
        assert all(isinstance(v, str) for v in RAW["fields"][key].get("values", {})), key
        assert bool(values) == (spec.kind in (FieldKind.CHOICE, FieldKind.MULTI)), key
        for value, v in values.items():
            said = v.say or spec.prompt or spec.values_from
            assert said or value in ("other", "abnormal"), f"{key}={value}"


def test_rules_and_constraints_name_fields_and_values_that_exist() -> None:
    rows = [*TABLE["steps"], *TABLE["rules"], *RAW["constraints"]]
    assert len({r["id"] for r in rows}) == len(rows)
    named = [(r["id"], r.get(part, {})) for r in rows for part in ("when", "if", "forbid")]
    named += [("additional", f) for f in TABLE["additional_features"]]
    named += [
        ("categorize", TABLE["categorize_when"]),
        ("ancillary", TABLE["ancillary"]["up"]["also"]),
    ]
    for name, conditions in named:
        for key, allowed in conditions.items():
            assert set(allowed) <= set(ONTO.values_of(key)), name
    for row in rows:
        assert row["source"] and set(row.get("size", {}).values()) <= set(LIMITS), row["id"]
        assert set(row.get("require", [])) <= set(ONTO.fields), row["id"]


def test_the_report_places_every_finding_once() -> None:
    report = RAW["report"]
    placed = [f for s in report["sections"].values() for f in s["fields"]]
    placed += [f for line in report["lesion_lines"] for f in line]
    assert len(placed) == len(set(placed))
    elsewhere = {k for k in ONTO.fields if k.startswith(("exam.", "impression."))}
    elsewhere |= {"liver.observation", "nodule.physician_category"}
    assert set(placed) | elsewhere == set(ONTO.fields)
    for name, section in report["sections"].items():
        assert any(v.benign for f in section["fields"] for v in ONTO.values_of(f).values()), name


def from_table(said: dict[str, str], size: float) -> list[str]:
    """Categories of the table rows that hold."""
    count = sum(said[k] in v for f in TABLE["additional_features"] for k, v in f.items())
    return [
        r["category"]
        for r in TABLE["rules"]
        if count in r["additional"]
        and all(said[k] in v for k, v in r["when"].items())
        and size >= LIMITS.get(r["size"].get("min"), 0)
        and size < LIMITS.get(r["size"].get("lt"), size + 1)
    ]


# the table of p. 8 written a second time: [none, one, two or more] by column
CELLS = {
    ("none", 9.9): "334", ("none", 10): "334", ("none", 19.9): "334", ("none", 20): "344",
    ("nonrim", 9.9): "344", ("nonrim", 20): "455", ("nonrim", 60): "455",
}  # fmt: skip
FEATURES = list(
    itertools.product(
        ["none", "nonperipheral", "unclear"],
        ["none", "enhancing", "nonenhancing", "unclear"],
        ["none", "threshold", "subthreshold", "no_prior", "unclear"],
    )
)


@pytest.mark.parametrize(("washout", "capsule", "growth"), FEATURES)
def test_every_cell_of_the_table_has_one_row(washout: str, capsule: str, growth: str) -> None:
    said = {"nodule.washout": washout, "nodule.capsule": capsule, "nodule.growth": growth}
    count = (washout == "nonperipheral") + (capsule == "enhancing") + (growth == "threshold")
    for (aphe, size), column in CELLS.items():
        want = [f"LR-{column[min(count, 2)]}"]
        assert from_table({**said, "nodule.aphe": aphe}, size) == want, (aphe, size)
        if aphe == "none":  # not sure: counted as absent
            assert from_table({**said, "nodule.aphe": "unclear"}, size) == want
    # 10-19 mm with one more feature: LR-4 for a capsule, LR-5 for washout or growth
    middle = ["LR-3", "LR-4" if capsule == "enhancing" else "LR-5", "LR-5"][min(count, 2)]
    for size in (10, 15, 19, 19.9):
        assert from_table({**said, "nodule.aphe": "nonrim"}, size) == [middle]


def test_rim_enhancement_never_reaches_the_table() -> None:
    said = {"nodule.washout": "nonperipheral", "nodule.capsule": "enhancing"}
    assert from_table({**said, "nodule.growth": "none", "nodule.aphe": "rim"}, 30) == []
    assert "rim" in next(s for s in TABLE["steps"] if s["id"] == "L-M-RIM")["when"]["nodule.aphe"]
