"""Scoring cases from the physician-reviewed handoff (TC01-TC18), with ACR TI-RADS 2017 as the
reference wherever the handoff differed from it: mixed cystic-solid scores 1 point, TR5 uses the
10 mm FNA / 5 mm follow-up thresholds, and a capsule or isthmus relation does not change the
recommendation.
"""

import pytest

from app.domain.tirads.scoring import NoduleFeatures, assess
from app.schemas.assessment import RecommendationAction, TrStatus

FNA, FOLLOW, NONE = (
    RecommendationAction.FNA,
    RecommendationAction.FOLLOW_UP,
    RecommendationAction.NONE,
)
MIXED_SOLID = ("mixed_cystic_solid", "solid")
MIXED_CYSTIC = ("mixed_cystic_solid", "cystic")

# id, (composition, predominant), echogenicity, shape, margin, foci, max_mm, points, level, action
CASES = [
    ("TC01", ("solid", None), "hypoechoic", "wider_than_tall", "irregular",
     ("macrocalcifications",), 4.2, 7, "TR5", NONE),
    ("TC02", ("solid", None), "hypoechoic", "wider_than_tall", "smooth", ("none",), 4.2, 4,
     "TR4", NONE),
    ("TC03", ("solid", None), "isoechoic", "wider_than_tall", "smooth", ("none",), 6, 3, "TR3",
     NONE),
    ("TC04", MIXED_SOLID, "isoechoic", "wider_than_tall", "smooth", ("none",), 5.1, 2, "TR2",
     NONE),
    ("TC05", ("solid", None), "hypoechoic", "taller_than_wide", "irregular",
     ("punctate_echogenic_foci",), 4.1, 12, "TR5", NONE),
    ("TC06", ("solid", None), "hypoechoic", "taller_than_wide", "irregular", ("none",), 2.5, 9,
     "TR5", NONE),
    ("TC07", ("cystic", None), None, None, None, None, 2, 0, "TR1", NONE),
    ("TC08", MIXED_SOLID, "isoechoic", "wider_than_tall", "smooth", ("none",), 18.3, 2, "TR2",
     NONE),
    ("TC09", MIXED_CYSTIC, None, None, None, None, 8.7, 2, "TR2", NONE),
    ("TC10", ("spongiform", None), "isoechoic", "taller_than_wide", "smooth",
     ("punctate_echogenic_foci",), 12, 0, "TR1", NONE),
    ("TC11", MIXED_CYSTIC, "anechoic", "wider_than_tall", "smooth", ("none",), 10, 1, "TR2",
     NONE),
    ("TC12", ("solid", None), "isoechoic", "wider_than_tall", "smooth", ("none",), 25, 3, "TR3",
     FNA),
    ("TC13", ("solid", None), "isoechoic", "wider_than_tall", "smooth", ("none",), 24.9, 3,
     "TR3", FOLLOW),
    ("TC14", ("solid", None), "hypoechoic", "wider_than_tall", "smooth", ("none",), 15, 4, "TR4",
     FNA),
    ("TC15", ("solid", None), "hypoechoic", "wider_than_tall", "lobulated",
     ("punctate_echogenic_foci",), 8, 9, "TR5", FOLLOW),
    ("TC16", ("solid", None), "hypoechoic", "wider_than_tall", "smooth",
     ("macrocalcifications", "peripheral_calcifications"), 12, 7, "TR5", FNA),
    ("TC17", ("solid", None), "hypoechoic", "wider_than_tall", "smooth", ("none",), 6, 4, "TR4",
     NONE),
    ("TC18", ("solid", None), "hypoechoic", "wider_than_tall", "smooth", ("none",), 6, 4, "TR4",
     NONE),
]  # fmt: skip


@pytest.mark.parametrize(
    ("case", "comp", "echo", "shape", "margin", "foci", "size", "points", "level", "action"),
    CASES,
    ids=[c[0] for c in CASES],
)
def test_handoff_case(rules, case, comp, echo, shape, margin, foci, size, points, level, action):
    features = NoduleFeatures(
        composition=comp[0],
        echogenicity=echo,
        shape=shape,
        margin=margin,
        echogenic_foci=foci,
        dimensions_mm=(size,),
        predominant=comp[1],
    )
    a = assess(1, features, rules)
    assert a.tr_status is TrStatus.COMPLETE
    assert (a.points.total, a.tr_level, a.recommendation.action) == (points, level, action)


def test_undescribed_mixed_cystic_nodule_uses_acr_indeterminate_values(rules) -> None:
    a = assess(1, NoduleFeatures(composition="mixed_cystic_solid", predominant="cystic"), rules)
    assert a.defaulted_features == ["echogenicity", "shape", "margin", "echogenic_foci"]
    assert a.points.echogenicity == 1


def test_undescribed_solid_nodule_stays_provisional(rules) -> None:
    a = assess(1, NoduleFeatures(composition="solid", dimensions_mm=(20,)), rules)
    assert a.tr_status is TrStatus.PROVISIONAL
    assert a.defaulted_features == []
