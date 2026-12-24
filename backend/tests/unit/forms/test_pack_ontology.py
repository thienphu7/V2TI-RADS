"""A form pack's ontology is read once, leniently, and gives a field registry of its own."""

from pathlib import Path

import pytest

from app.domain.common.fields import is_valid_value, spec_for
from app.domain.common.registry import registry_from_pack
from app.domain.tirads.fields import TIRADS_REGISTRY
from app.forms import LUNGRADS_FORM_ID, pack_ontology
from app.forms.fields import FieldKind
from app.forms.ontology import PackOntologyError, read_pack_ontology


def lung():
    return pack_ontology("data/forms", LUNGRADS_FORM_ID)[0]


def test_the_lung_ontology_is_read_with_its_fields_and_categories() -> None:
    onto = lung()
    assert onto.standard.rules_version == "ACR-LungRADS-v2022"
    assert onto.field("nodule.attenuation").kind is FieldKind.CHOICE
    assert [c.code for c in onto.categories()] == ["0", "1", "2", "3", "4A", "4B", "4X"]


def test_values_from_follow_another_field_or_the_categories() -> None:
    onto = lung()
    assert list(onto.values_of("airway.evolution")) == list(onto.values_of("nodule.evolution"))
    assert list(onto.values_of("impression.category")) == ["0", "1", "2", "3", "4A", "4B", "4X"]


def test_the_ontology_is_parsed_once_per_pack() -> None:
    assert pack_ontology("data/forms", LUNGRADS_FORM_ID) is pack_ontology(
        "data/forms", LUNGRADS_FORM_ID
    )


def test_a_pack_without_an_ontology_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(PackOntologyError):
        read_pack_ontology(tmp_path)


def test_the_lung_registry_has_report_and_lesion_fields() -> None:
    registry = registry_from_pack(lung(), LUNGRADS_FORM_ID)
    assert "exam.comparison" in registry.report
    assert "impression.category" in registry.report
    assert "attenuation" in registry.lesion
    assert "nodule.attenuation" not in registry.report
    spec = spec_for("nodules.3.attenuation", registry)
    assert spec is not None and spec.options == ("solid", "part_solid", "ground_glass")


def test_lung_values_are_checked_against_the_lung_registry() -> None:
    registry = registry_from_pack(lung(), LUNGRADS_FORM_ID)
    assert is_valid_value("impression.category", "4A", registry)
    assert not is_valid_value("impression.category", "TR4", registry)
    assert is_valid_value("nodules.1.size", {"long_mm": 6.2, "short_mm": 4.1}, registry)
    assert not is_valid_value("nodules.1.size", {"length_mm": 6.2}, registry)
    assert is_valid_value("nodules.1.volume_mm3", 1767, registry)
    assert is_valid_value("exam.pack_years", 0, registry)
    assert is_valid_value("incidental.significant", True, registry)
    assert is_valid_value("nodules.1001._added", True, registry)


def test_tirads_keeps_its_own_fields_by_default() -> None:
    assert spec_for("gland.right_lobe", TIRADS_REGISTRY) is not None
    assert spec_for("impression.category", TIRADS_REGISTRY) is None
    assert not is_valid_value("nodules.1.size", {"long_mm": 6.2}, TIRADS_REGISTRY)
    assert not is_valid_value("nodules.1.attenuation", "solid", TIRADS_REGISTRY)
    assert not is_valid_value("gland.isthmus_thickness_mm", 0, TIRADS_REGISTRY)
