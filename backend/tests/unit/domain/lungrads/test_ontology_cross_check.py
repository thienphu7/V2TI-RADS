"""Every row of the ontology's `assessment` block against the engine (ADR 0012 §3).

For each exam rule, lesion rule and upgrade of `data/forms/lungrads-2022/ontology.yaml`, inputs
are built from the row's `when` values (every combination) and on both sides of each size
boundary (mean diameter and volume); inside, the engine must give the row's category and fire
its id; outside, it must not fire it. The test fails on a row the engine does not implement and
on an engine rule id with no row, except the engine rules awaiting physician review below.
Synthetic inputs only.
"""

import itertools
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import pytest

from app.domain.lungrads.assess import assess_exam
from app.domain.lungrads.models import (
    Category,
    ExamInput,
    Lesion,
    NoduleInput,
    RuleId,
)
from tests.unit.domain.lungrads.ontology_data import load_ontology

ONTOLOGY = load_ontology()
ASSESSMENT = ONTOLOGY["assessment"]
FIELDS = ONTOLOGY["fields"]
THRESHOLDS = ONTOLOGY["thresholds"]

# Engine rules with no ontology row, awaiting physician review
# (docs/forms/lungrads/doi-chieu-ontology-pr90.md §3). Keep this list short: a rule leaves it
# when the ontology gets a row for it.
AWAITING_REVIEW = {
    RuleId.P1: "stable or smaller solid / part-solid nodule, prior not 3 / 4A: one step down",
    RuleId.P2: "ground-glass nodule >= 30 mm growing: 3",
    RuleId.P3: "subsegmental airway nodule growing: as a solid nodule",
    RuleId.P4: "thick-walled or multilocular cyst stable at follow-up: 3",
    RuleId.P5: "thin-walled cyst: not categorized",
}
# ontology inferences the engine applies itself
ENGINE_INFERENCES = {RuleId.I02}
# row values the engine scores under an awaiting-review rule instead of the row
OVERRIDDEN = {("C4A-THICK-WALLED", "cyst.change", "stable"): (RuleId.P4, Category.C3)}

# a solid baseline nodule of each category, for exam rules and the 4X upgrade
SOLID_MM = {"2": 5.0, "3": 7.0, "4A": 10.0, "4B": 16.0}
STEP = {"mm": 0.1, "mm3": 1.0}
SIZE_FIELDS = {
    "nodule.mean_diameter_mm": {"mm": "mean_diameter_mm", "mm3": "volume_mm3"},
    "nodule.solid_component_mm": {
        "mm": "solid_component_mm",
        "mm3": "solid_component_volume_mm3",
    },
}
PART_SOLID_TOTAL = {"mm": 10.0, "mm3": 524.0}  # when a row bounds the solid component only

EXAM_ROWS = ASSESSMENT["exam_rules"]
LESION_ROWS = ASSESSMENT["rules"]
UPGRADE_ROWS = ASSESSMENT["upgrades"]
ROW_IDS = {row["id"] for row in EXAM_ROWS + LESION_ROWS + UPGRADE_ROWS}


def test_every_ontology_row_is_an_engine_rule() -> None:
    assert ROW_IDS - {r.value for r in RuleId} == set()


def test_every_engine_rule_has_an_ontology_row_or_awaits_review() -> None:
    without_row = {r for r in RuleId if r.value not in ROW_IDS}
    assert without_row == set(AWAITING_REVIEW) | ENGINE_INFERENCES


def test_engine_inferences_are_ontology_inferences() -> None:
    inferences = {row["id"] for row in ONTOLOGY["inferences"]}
    assert {r.value for r in ENGINE_INFERENCES} <= inferences


def test_every_lesion_kind_of_the_ontology_is_an_engine_lesion() -> None:
    assert {row["lesion"] for row in LESION_ROWS} <= {k.value for k in Lesion}


# --- building inputs from ontology field keys -------------------------------------------------


def engine_field(key: str) -> tuple[str, str]:
    """Model ("nodule" or "exam") and attribute of an ontology field key.

    The engine keeps the field name on its own model and the group as a prefix otherwise.
    """
    group, name = key.split(".", 1)
    if group == "nodule":
        return "nodule", name
    if group in ("airway", "cyst"):
        return "nodule", f"{group}_{name}"
    if group == "exam":
        return "exam", name
    return "exam", f"{group}_{name}"


def engine_value(key: str, value: Any) -> Any:
    return (value,) if FIELDS[key]["kind"] == "multi" else value


def split(values: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Ontology field values -> (NoduleInput kwargs, ExamInput kwargs)."""
    nodule: dict[str, Any] = {}
    exam: dict[str, Any] = {}
    for key, value in values.items():
        model, name = engine_field(key)
        (nodule if model == "nodule" else exam)[name] = engine_value(key, value)
    return nodule, exam


def lesion(kind: str, **values: Any) -> NoduleInput:
    """A lesion from plain ontology values (strings, as the YAML holds them)."""
    return NoduleInput.model_validate({"lesion": kind, **values})


def combinations(when: dict[str, list[Any]]) -> Iterator[dict[str, Any]]:
    keys = list(when)
    for values in itertools.product(*(when[k] for k in keys)):
        yield dict(zip(keys, values, strict=True))


def lesion_defaults(row: dict[str, Any]) -> dict[str, Any]:
    """Ontology values a row leaves open, filled so the engine can score the lesion."""
    lesion = row["lesion"]
    if lesion == "airway":
        return {"airway.evolution": "baseline"}
    if lesion == "cyst":
        return {"cyst.type": "thick_walled", "cyst.change": "baseline"}
    # stepped rows (prior category) are about stable or smaller lesions
    evolution = "stable" if "nodule.prior_category" in row["when"] else "baseline"
    return {"nodule.attenuation": "solid", "nodule.evolution": evolution}


# --- boundaries -------------------------------------------------------------------------------


def bounds(spec: dict[str, str], unit: str) -> tuple[float | None, float | None]:
    low = THRESHOLDS[spec["min"]][unit] if "min" in spec else None
    high = THRESHOLDS[spec["lt"]][unit] if "lt" in spec else None
    return low, high


def boundary_points(spec: dict[str, str], unit: str) -> list[tuple[float, bool]]:
    """(value, inside the range) on both sides of each bound of a half-open range."""
    low, high = bounds(spec, unit)
    points: list[tuple[float, bool]] = []
    if low is not None:
        points += [(low, True), (round(low - STEP[unit], 1), False)]
    if high is not None:
        points += [(round(high - STEP[unit], 1), True), (high, False)]
    return points


def typical(spec: dict[str, str], unit: str) -> float:
    """A value inside the range."""
    low, high = bounds(spec, unit)
    if low is not None:
        return low
    assert high is not None
    return round(high - STEP[unit], 1)


def sizes(
    row: dict[str, Any], attenuation: str | None
) -> Iterator[tuple[str, dict[str, float], bool]]:
    """(label, size kwargs, inside) around every bound of the row's size ranges."""
    ranges = {k: row[k] for k in ("size", "solid_component") if k in row}
    if not ranges:
        if row["lesion"] == "nodule":
            total = PART_SOLID_TOTAL["mm"] if attenuation == "part_solid" else SOLID_MM["3"]
            yield "", {"mean_diameter_mm": total}, True
        else:
            yield "", {}, True
        return
    for unit in ("mm", "mm3"):
        for tested, spec in ranges.items():
            for value, inside in boundary_points(spec, unit):
                kw = {SIZE_FIELDS[spec["field"]][unit]: value}
                other = next((s for k, s in ranges.items() if k != tested), None)
                total_name = SIZE_FIELDS["nodule.mean_diameter_mm"][unit]
                solid_name = SIZE_FIELDS["nodule.solid_component_mm"][unit]
                if tested == "size" and other is not None:
                    kw[solid_name] = min(typical(other, unit), value)  # a part within the whole
                elif tested == "solid_component":
                    whole = typical(other, unit) if other else PART_SOLID_TOTAL[unit]
                    kw[total_name] = max(whole, value)
                side = "in" if inside else "out"
                yield f"{tested}={value:g}{unit}-{side}", kw, inside


# --- cases ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Case:
    """An input built from a row: the expected category and rule, or a rule that must not fire."""

    exam: ExamInput
    rule: RuleId
    category: Category | None  # None: the rule must not fire
    suggest_only: bool = False


def label(values: dict[str, Any]) -> str:
    return ",".join(f"{k.split('.', 1)[1]}={v}" for k, v in values.items())


def lesion_cases() -> Iterator[Any]:
    for row in LESION_ROWS:
        for values in combinations(row["when"]):
            filled = {**lesion_defaults(row), **values}
            override = next(
                (
                    hit
                    for (row_id, key, value), hit in OVERRIDDEN.items()
                    if row_id == row["id"] and filled.get(key) == value
                ),
                None,
            )
            for size_label, size_kw, inside in sizes(row, filled.get("nodule.attenuation")):
                nodule_kw, exam_kw = split(filled)
                nodule = lesion(row["lesion"], **nodule_kw, **size_kw)
                exam = ExamInput.model_validate({"nodules": (nodule,), **exam_kw})
                if not inside:
                    case = Case(exam, RuleId(row["id"]), None)
                elif override is not None:
                    case = Case(exam, override[0], override[1])
                else:
                    case = Case(exam, RuleId(row["id"]), Category(row["category"]))
                yield pytest.param(case, id=f"{row['id']}[{label(values)}]{size_label}")
            for key, values_unless in row.get("unless", {}).items():
                for value in values_unless:
                    nodule_kw, exam_kw = split({**filled, key: value})
                    nodule = lesion(row["lesion"], **nodule_kw)
                    exam = ExamInput.model_validate({"nodules": (nodule,), **exam_kw})
                    case = Case(exam, RuleId(row["id"]), None)
                    yield pytest.param(case, id=f"{row['id']}[{label(values)}]unless-{key}={value}")


def exam_cases() -> Iterator[Any]:
    for row in EXAM_ROWS:
        for values in combinations(row["when"]):
            _, exam_kw = split(values)
            counted = "lungs.nodule_count" in row["when"]
            nodules = (
                () if counted else (lesion("nodule", attenuation="solid", mean_diameter_mm=7),)
            )
            exam = ExamInput.model_validate({"nodules": nodules, **exam_kw})
            suggest_only = bool(row.get("suggest_only"))
            category = Category(row["category"])
            if suggest_only:
                category = assess_exam(ExamInput(nodules=nodules)).category or category
            case = Case(exam, RuleId(row["id"]), category, suggest_only)
            yield pytest.param(case, id=f"{row['id']}[{label(values)}]")


def upgrade_cases() -> Iterator[Any]:
    for row in UPGRADE_ROWS:
        below = [c for c in SOLID_MM if c not in row["from"]]
        for key, values in row["when_any"].items():
            for value in values:
                nodule_kw, exam_kw = split({key: value})
                for code in [*row["from"], *below]:
                    nodule = lesion(
                        "nodule",
                        attenuation="solid",
                        evolution="baseline",
                        mean_diameter_mm=SOLID_MM[code],
                        **nodule_kw,
                    )
                    inside = code in row["from"]
                    case = Case(
                        ExamInput.model_validate({"nodules": (nodule,), **exam_kw}),
                        RuleId(row["id"]),
                        Category(code) if inside else None,
                        suggest_only=bool(row.get("confirm")),
                    )
                    side = "from" if inside else "below"
                    yield pytest.param(case, id=f"{row['id']}[{key}={value}]{side}-{code}")


@pytest.mark.parametrize("case", list(lesion_cases()))
def test_lesion_row(case: Case) -> None:
    result = assess_exam(case.exam)
    a = result.nodules[0]
    if case.category is None:
        assert case.rule not in a.rules
    else:
        assert case.rule in a.rules
        assert a.category == case.category


@pytest.mark.parametrize("case", list(exam_cases()))
def test_exam_row(case: Case) -> None:
    result = assess_exam(case.exam)
    assert case.rule in result.rules
    assert result.category == case.category
    if case.suggest_only:
        assert result.suggest_0


@pytest.mark.parametrize("case", list(upgrade_cases()))
def test_upgrade_row(case: Case) -> None:
    # 4X is suggested (`confirm: true`): the lesion keeps its category
    a = assess_exam(case.exam).nodules[0]
    if case.category is None:
        assert case.rule not in a.rules
        assert not a.suggest_4x
    else:
        assert case.rule in a.rules
        assert a.category == case.category
        assert a.suggest_4x is case.suggest_only


def test_the_cross_check_reaches_every_ontology_row() -> None:
    reached = {
        p.values[0].rule
        for p in [*lesion_cases(), *exam_cases(), *upgrade_cases()]
        if p.values[0].category is not None
    }
    assert {r.value for r in reached} >= ROW_IDS
