from app.domain.tirads.scoring import NoduleFeatures, assess
from app.schemas.assessment import RecommendationAction, TrStatus


def test_solid_very_hypoechoic_irregular_nodule_is_tr5(rules) -> None:
    a = assess(
        1,
        NoduleFeatures(
            "solid", "very_hypoechoic", "wider_than_tall", "irregular", ("none",), (4.2, 2.7, 5.2)
        ),
        rules,
    )
    assert a.points.total == 7
    assert a.tr_level == "TR5"
    assert a.tr_status is TrStatus.COMPLETE
    assert a.recommendation.action is RecommendationAction.FOLLOW_UP  # 5.2 mm: >= 5, < 10


def test_tr5_at_or_above_10_mm_needs_fna(rules) -> None:
    a = assess(
        1,
        NoduleFeatures(
            "solid", "hypoechoic", "taller_than_wide", "smooth", ("none",), (10.9, 8.5, 9.2)
        ),
        rules,
    )
    assert a.tr_level == "TR5"
    assert a.recommendation.action is RecommendationAction.FNA


def test_tr4_between_follow_up_and_fna_thresholds_is_followed(rules) -> None:
    a = assess(
        1,
        NoduleFeatures(
            "solid",
            "hyperechoic",
            "wider_than_tall",
            "smooth",
            ("macrocalcifications",),
            (11.3, 10.3, 9.2),
        ),
        rules,
    )
    assert (a.points.total, a.tr_level) == (4, "TR4")
    assert a.recommendation.action is RecommendationAction.FOLLOW_UP
    assert a.recommendation.schedule == "1, 2, 3 và 5 năm"


def test_cyst_is_tr1_without_other_categories(rules) -> None:
    a = assess(1, NoduleFeatures(composition="cystic", dimensions_mm=(2.7,)), rules)
    assert a.tr_level == "TR1"
    assert a.tr_status is TrStatus.COMPLETE
    assert a.missing_features == []
    assert a.recommendation.action is RecommendationAction.NONE


def test_echogenic_foci_points_are_additive(rules) -> None:
    a = assess(
        1,
        NoduleFeatures(
            "solid",
            "isoechoic",
            "wider_than_tall",
            "smooth",
            ("macrocalcifications", "punctate_echogenic_foci"),
            (9,),
        ),
        rules,
    )
    assert a.points.echogenic_foci == 4


def test_missing_category_gives_a_provisional_lower_bound(rules) -> None:
    a = assess(1, NoduleFeatures(echogenicity="hypoechoic", margin="irregular"), rules)
    assert a.tr_status is TrStatus.PROVISIONAL
    assert a.tr_level == "TR4"
    assert set(a.missing_features) == {"size", "composition", "shape", "echogenic_foci"}
    assert a.recommendation.action is RecommendationAction.UNDETERMINED


def test_provisional_level_already_above_fna_threshold_recommends_fna(rules) -> None:
    a = assess(
        1, NoduleFeatures("solid", "very_hypoechoic", "taller_than_wide", None, None, (12,)), rules
    )
    assert a.tr_status is TrStatus.PROVISIONAL
    assert a.recommendation.action is RecommendationAction.FNA


def test_nothing_described_is_insufficient(rules) -> None:
    a = assess(1, NoduleFeatures(), rules)
    assert a.tr_status is TrStatus.INSUFFICIENT
    assert a.tr_level is None
