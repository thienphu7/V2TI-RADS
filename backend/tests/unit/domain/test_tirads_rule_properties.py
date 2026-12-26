"""TI-RADS on every combination, against a second implementation written here from the papers.

ACR 2017 and the department's two FNA rules. The other scoring tests are chosen cases.
"""

import itertools

import pytest

from app.domain.tirads.rules import rules_from_ontology
from app.domain.tirads.scoring import NoduleFeatures, assess, location_tags, with_physician_level
from app.forms.tirads import get_ontology
from app.schemas.assessment import RecommendationAction, TrStatus

# --- TI-RADS ------------------------------------------------------------------------------------
# Tessler et al., J Am Coll Radiol 2017;14:587-595, figure 1. "indeterminate" is the ACR's row for
# a category that cannot be judged.
COMPOSITION = {"cystic": 0, "spongiform": 0, "mixed_cystic_solid": 1, "solid": 2,
               "indeterminate_calcification": 2}  # fmt: skip
ECHOGENICITY = {"anechoic": 0, "hyperechoic": 1, "isoechoic": 1, "indeterminate": 1,
                "hypoechoic": 2, "very_hypoechoic": 3}  # fmt: skip
SHAPE = {"wider_than_tall": 0, "taller_than_wide": 3}
MARGIN = {"smooth": 0, "ill_defined": 0, "indeterminate": 0, "lobulated": 2, "irregular": 2,
          "extrathyroidal_extension": 3}  # fmt: skip
FOCI = {"large_comet_tail": 0, "macrocalcifications": 1, "peripheral_calcifications": 2,
        "punctate_echogenic_foci": 3}  # fmt: skip
SETS_OF_FOCI = [None, ("none",)] + [
    c for n in range(1, len(FOCI) + 1) for c in itertools.combinations(FOCI, n)
]
SIZES = [None, 4.9, 5, 9.9, 10, 14.9, 15, 24.9, 25, 40]
FNA, FOLLOW, NONE = (
    RecommendationAction.FNA,
    RecommendationAction.FOLLOW_UP,
    RecommendationAction.NONE,
)
OPEN = RecommendationAction.UNDETERMINED
ACR = rules_from_ontology(get_ontology(), department_rules=False)
DEPARTMENT = rules_from_ontology(get_ontology())


def level_of(points: int) -> str:
    # one point has no level in the ACR table; the department puts it in TR2
    return "TR1" if points == 0 else "TR2" if points <= 2 else "TR3" if points == 3 else (
        "TR4" if points <= 6 else "TR5"
    )  # fmt: skip


def advice(level: str, size: float | None, complete: bool) -> RecommendationAction:
    fna, follow = {"TR3": (25, 15), "TR4": (15, 10), "TR5": (10, 5)}.get(level, (None, None))
    if fna is None and complete:
        return NONE
    if size is None:
        return OPEN
    if fna is not None and size >= fna:
        return FNA
    if not complete:
        return OPEN
    return FOLLOW if follow is not None and size >= follow else NONE


def features() -> list[NoduleFeatures]:
    return [
        NoduleFeatures(c, e, s, m, f)
        for c in (None, *COMPOSITION)
        for e in (None, *ECHOGENICITY)
        for s in (None, *SHAPE)
        for m in (None, *MARGIN)
        for f in SETS_OF_FOCI
    ]


def expected(f: NoduleFeatures) -> tuple[int | None, bool]:
    """Points and whether every category is described."""
    if f.composition in ("cystic", "spongiform"):
        return 0, True
    foci = None if f.echogenic_foci is None else sum(FOCI.get(v, 0) for v in f.echogenic_foci)
    parts = [
        COMPOSITION.get(f.composition or ""), ECHOGENICITY.get(f.echogenicity or ""),
        SHAPE.get(f.shape or ""), MARGIN.get(f.margin or ""), foci,
    ]  # fmt: skip
    known = [p for p in parts if p is not None]
    return (sum(known) if known else None), len(known) == len(parts)


def test_every_tirads_combination_gets_the_points_of_the_acr_table() -> None:
    for i, f in enumerate(features()):
        points, complete = expected(f)
        size = SIZES[i % len(SIZES)]
        a = assess(1, NoduleFeatures(**{**vars(f), "dimensions_mm": (size,) if size else ()}), ACR)
        assert a.points.total == points, f
        if f.composition is not None:
            assert a.points.composition == COMPOSITION[f.composition], f
        if points is None:
            assert a.tr_level is None and a.tr_status is TrStatus.INSUFFICIENT, f
            assert a.recommendation.action is OPEN, f
            continue
        assert a.tr_level == level_of(points), f
        assert a.tr_status is (TrStatus.COMPLETE if complete else TrStatus.PROVISIONAL), f
        assert a.recommendation.action is advice(a.tr_level, size, complete), (f, size)


# one nodule per level: 0, 2, 3, 4 and 7 points
BY_LEVEL = {
    "TR1": NoduleFeatures("cystic"),
    "TR2": NoduleFeatures(
        "mixed_cystic_solid", "isoechoic", "wider_than_tall", "smooth", ("none",)
    ),
    "TR3": NoduleFeatures("solid", "isoechoic", "wider_than_tall", "smooth", ("none",)),
    "TR4": NoduleFeatures("solid", "hypoechoic", "wider_than_tall", "smooth", ("none",)),
    "TR5": NoduleFeatures("solid", "hypoechoic", "taller_than_wide", "smooth", ("none",)),
}


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("level", BY_LEVEL)
@pytest.mark.parametrize("place", [None, "isthmus", "subcapsular"])
def test_every_level_size_and_place_gets_its_advice(
    level: str, size: float | None, place: str | None
) -> None:
    f = NoduleFeatures(
        **{
            **vars(BY_LEVEL[level]),
            "dimensions_mm": (3.0, size) if size else (),
            "locations": frozenset({place} if place else ()),
        }
    )
    always = level == "TR5" or (level == "TR4" and place is not None)
    by_table = advice(level, size, complete=True)
    assert assess(1, f, ACR).recommendation.action is by_table
    a = assess(1, f, DEPARTMENT)
    assert a.tr_level == level
    assert a.recommendation.action is (FNA if always else by_table)
    # the same level said by the physician gets the same advice
    start = assess(1, NoduleFeatures(dimensions_mm=f.dimensions_mm), DEPARTMENT)
    said = with_physician_level(start, level, DEPARTMENT, f.locations)
    assert said.recommendation.action is a.recommendation.action


def test_mostly_cystic_nodules_get_the_department_defaults_and_say_so() -> None:
    a = assess(1, NoduleFeatures("mixed_cystic_solid", predominant="cystic"), DEPARTMENT)
    assert (a.points.total, a.tr_level, a.tr_status) == (2, "TR2", TrStatus.COMPLETE)
    assert a.defaulted_features == ["echogenicity", "shape", "margin", "echogenic_foci"]
    solid = assess(1, NoduleFeatures("mixed_cystic_solid", predominant="solid"), DEPARTMENT)
    assert solid.tr_status is TrStatus.PROVISIONAL and not solid.defaulted_features


@pytest.mark.parametrize(
    ("lobe", "detail", "margin", "tags"),
    [
        ("isthmus", None, None, {"isthmus"}),
        ("right", "sát BAO tuyến", None, {"subcapsular"}),
        ("right", "gần khí quản", None, set()),
        ("right", None, "extrathyroidal_extension", {"subcapsular"}),
        ("isthmus", "sát vỏ bao", "smooth", {"isthmus", "subcapsular"}),
        (None, None, None, set()),
    ],
)
def test_the_places_the_department_rules_look_at(lobe, detail, margin, tags) -> None:
    assert location_tags(lobe, detail, margin) == tags
