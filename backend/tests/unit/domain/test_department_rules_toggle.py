"""V2T_DEPARTMENT_RULES switches the department FNA rules (ADR 0005) without an ontology edit."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.tirads.scoring import NoduleFeatures, assess, location_tags, with_physician_level
from app.main import create_app
from app.schemas.assessment import RecommendationAction
from app.services.reports import load_rules

TR5_8MM = NoduleFeatures(
    "solid", "very_hypoechoic", "wider_than_tall", "irregular", ("none",), (8.0, 6.0, 5.0)
)
TR4_12MM_AT_CAPSULE = NoduleFeatures(
    "solid", "hyperechoic", "wider_than_tall", "smooth", ("macrocalcifications",), (12.0,),
    locations=location_tags("right", "sát bao giáp"),
)  # fmt: skip


def test_rules_on_by_default() -> None:
    assert Settings(_env_file=None).department_rules is True
    assert [r.id for r in load_rules().fna_always] == ["F01", "F02"]


@pytest.mark.parametrize("raw", ["off", "false", "0"])
def test_off_is_read_from_the_environment(monkeypatch, raw) -> None:
    monkeypatch.setenv("V2T_DEPARTMENT_RULES", raw)
    assert Settings(_env_file=None).department_rules is False


def test_off_gives_pure_acr_recommendations() -> None:
    acr = load_rules(department_rules=False)
    assert acr.fna_always == []
    tr5 = assess(1, TR5_8MM, acr)
    assert tr5.tr_level == "TR5"
    assert tr5.recommendation.action is RecommendationAction.FOLLOW_UP  # ACR: FNA >= 10 mm
    tr4 = assess(1, TR4_12MM_AT_CAPSULE, acr)
    assert tr4.tr_level == "TR4"
    assert tr4.recommendation.action is RecommendationAction.FOLLOW_UP  # ACR: FNA >= 15 mm


def test_on_applies_the_department_rules() -> None:
    dept = load_rules(department_rules=True)
    for features in (TR5_8MM, TR4_12MM_AT_CAPSULE):
        rec = assess(1, features, dept).recommendation
        assert rec.action is RecommendationAction.FNA
        assert "quy định khoa" in rec.rationale


def test_department_rules_apply_to_the_level_the_physician_confirms() -> None:
    # 3 points (TR3) by the features, at the capsule, 12 mm; the physician reads TR4
    tr3_at_capsule = NoduleFeatures(
        "solid", "isoechoic", "wider_than_tall", "smooth", ("none",), (12.0,),
        locations=location_tags("right", "sát bao giáp"),
    )  # fmt: skip
    dept = load_rules(department_rules=True)
    a = assess(1, tr3_at_capsule, dept)
    assert a.tr_level == "TR3"
    picked = with_physician_level(a, "TR4", dept, tr3_at_capsule.locations)
    assert picked.tr_level == "TR4"
    assert picked.recommendation.action is RecommendationAction.FNA  # F02: TR4 against the capsule
    acr = with_physician_level(
        a, "TR4", load_rules(department_rules=False), tr3_at_capsule.locations
    )
    assert acr.recommendation.action is RecommendationAction.FOLLOW_UP  # ACR TR4: FNA from 15 mm


def test_switch_changes_nothing_but_recommendations() -> None:
    on, off = load_rules(True), load_rules(False)
    a, b = assess(1, replace(TR5_8MM), on), assess(1, replace(TR5_8MM), off)
    assert (a.points, a.tr_level, a.tr_status) == (b.points, b.tr_level, b.tr_status)


@pytest.mark.parametrize(("flag", "ids"), [(True, ["F01", "F02"]), (False, [])])
def test_field_definitions_list_the_rules_in_force(store, flag, ids) -> None:
    settings = Settings(
        auth_required=False,
        _env_file=None,
        seed_demo=False,
        asr_preload=False,
        ui_dir="__none__",
        department_rules=flag,
    )
    with TestClient(create_app(settings=settings, store=store)) as c:
        defs = c.get("/api/v1/field-definitions").json()
    assert [r["id"] for r in defs["department_rules"]] == ids


def test_extrathyroidal_extension_counts_as_against_the_capsule() -> None:
    # department convention: extension beyond the gland breaks the capsule ("phá vỡ vỏ bao")
    assert location_tags("right", None, "extrathyroidal_extension") == {"subcapsular"}
    assert location_tags("right", None, "irregular") == frozenset()
    tr4_ete = NoduleFeatures(
        "solid", "isoechoic", "wider_than_tall", "extrathyroidal_extension", ("none",), (12.0,),
        locations=location_tags("right", None, "extrathyroidal_extension"),
    )  # fmt: skip
    dept = assess(1, tr4_ete, load_rules(department_rules=True))
    assert dept.tr_level == "TR4"
    assert dept.recommendation.action is RecommendationAction.FNA  # F02
    acr = assess(1, tr4_ete, load_rules(department_rules=False))
    assert acr.recommendation.action is RecommendationAction.FOLLOW_UP  # ACR TR4: FNA from 15 mm
