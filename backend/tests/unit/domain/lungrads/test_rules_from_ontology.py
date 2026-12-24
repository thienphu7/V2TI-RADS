"""The engine's numbers come from the pack ontology (ADR 0012 §3).

A threshold changed in the `ontology.yaml` of a Lung-RADS pack fails here until the engine's
default rule set follows it.
"""

import copy
from typing import Any

import pytest

from app.domain.lungrads.models import Category
from app.domain.lungrads.rules import (
    LUNGRADS_2022,
    LUNGRADS_2026,
    LungRadsOntologyError,
    LungRadsRules,
    rules_from_ontology,
)
from tests.unit.domain.lungrads.ontology_data import V2022, V2026, load_ontology

PACKS = pytest.mark.parametrize(
    ("form_id", "rules"), [(V2022, LUNGRADS_2022), (V2026, LUNGRADS_2026)]
)


@PACKS
def test_default_rules_equal_the_ontology(form_id: str, rules: LungRadsRules) -> None:
    assert rules_from_ontology(load_ontology(form_id)) == rules


def test_v2026_measures_growth_and_size_in_millimetres_only() -> None:
    assert LUNGRADS_2026.growth_mm == 2 and LUNGRADS_2026.growth_inclusive
    assert LUNGRADS_2026.growth_mm3 is None
    assert all(t.mm3 is None for t in LUNGRADS_2026.size_thresholds.values())


@PACKS
def test_every_size_threshold_of_the_ontology_is_read(form_id: str, rules: LungRadsRules) -> None:
    sized = {
        name
        for name, value in load_ontology(form_id)["thresholds"].items()
        if isinstance(value, dict) and "mm" in value
    }
    assert set(rules.size_thresholds) == sized


def test_a_changed_threshold_changes_the_rules() -> None:
    data: dict[str, Any] = copy.deepcopy(load_ontology())
    data["thresholds"]["d6"]["mm"] = 7
    rules = rules_from_ontology(data)
    assert rules.threshold("d6").mm == 7
    assert rules != LUNGRADS_2022


def test_a_missing_threshold_is_an_error() -> None:
    data: dict[str, Any] = copy.deepcopy(load_ontology())
    del data["thresholds"]["growth"]
    with pytest.raises(LungRadsOntologyError, match=r"thresholds.growth"):
        rules_from_ontology(data)


def test_a_threshold_that_is_not_a_number_is_an_error() -> None:
    data: dict[str, Any] = copy.deepcopy(load_ontology())
    data["eligibility"]["pack_years_min"] = "20"
    with pytest.raises(LungRadsOntologyError, match="pack_years_min"):
        rules_from_ontology(data)


@PACKS
@pytest.mark.parametrize("category", [c for c in Category if c not in (Category.C4B, Category.C4X)])
def test_engine_recommendation_is_one_of_the_ontology_recommendations(
    form_id: str, rules: LungRadsRules, category: Category
) -> None:
    listed = {
        row["code"]: row["recommendations"]
        for row in load_ontology(form_id)["assessment"]["categories"]
    }
    if category is Category.C0:
        engine = set(rules.zero_recommendations.values())
        # additional_imaging (lungs not fully evaluable) has no ontology value yet
        engine.discard("additional_imaging")
    else:
        engine = {rules.recommendations[category]}
    assert engine <= set(listed[category.value])
