"""O-RADS ultrasound v2022 against the rule rows of its pack, and the exam made of the lesions."""

import itertools
from functools import partial
from typing import Any

import pytest

from app.domain.orads.assess import assess
from app.domain.orads.lesion import Lesion, Limits, Notice, categorize, management
from app.forms import pack_ontology
from app.messages.orads import NOTICE_TEXTS
from app.schemas.rads_result import ExamResult, LesionResult

ONTO, RAW = pack_ontology("data/forms", "orads-us-2022")
TABLE = RAW["assessment"]
LIMITS = Limits.of_pack(RAW)
TEXTS = {row["id"]: row["text"] for row in TABLE["management_rows"]}
SIZES = [29.9, 30, 30.1, 50, 50.1, 99.9, 100]
STATUSES = ["pre", "post", "post_early", "post_late"]
NORMAL = {"ovary_right__status": "normal", "ovary_left__status": "normal", "adnexa__lesion": "none"}


def holds(row: dict[str, Any], lesion: Lesion) -> bool:
    """Whether a row of the pack is met."""
    size = float(lesion.size_mm or 0)
    said = {"min": size.__ge__, "gt": size.__gt__, "max": size.__le__, "lt": size.__lt__}
    return all(
        getattr(lesion, key.split(".")[1]) in allowed for key, allowed in row["when"].items()
    ) and all(
        said[op](float(RAW["thresholds"][limit])) for op, limit in row.get("size", {}).items()
    )


def every_lesion(kind: str) -> list[Lesion]:
    """A lesion of this type with every value of every input."""
    options = [
        ONTO.values_of(f"nodule.{key}")
        for key in ("contour", "papillary", "color_score", "shadowing")
    ]
    return [
        Lesion(kind, size, *read, status)
        for size, status, *read in itertools.product(SIZES, STATUSES, *options)
    ]


@pytest.mark.parametrize("kind", ONTO.values_of("nodule.type"))
def test_every_lesion_has_the_category_id_and_management_of_the_pack(kind: str) -> None:
    for lesion in every_lesion(kind):
        found = categorize(lesion, LIMITS)
        rows = [row for row in TABLE["rules"] if holds(row, lesion)]
        assert [found.rule] == ([r["id"] for r in rows] or [None]), lesion
        assert found.category == (rows[0]["category"] if rows else None), lesion
        assert bool(rows) or found.notice, lesion  # no row: the physician is told why
        if found.category:
            plans = TABLE["management_rows"]
            first = next(
                (p["id"] for p in plans if p["category"] == found.category and holds(p, lesion)),
                None,
            )
            assert management(lesion, found.category, LIMITS) == first, lesion


def test_every_row_of_the_pack_is_reached() -> None:
    rules, plans = set(), set()
    for lesion in itertools.chain(*(every_lesion(k) for k in ONTO.values_of("nodule.type"))):
        found = categorize(lesion, LIMITS)
        rules.add(found.rule)
        plans.add(management(lesion, found.category, LIMITS) if found.category else None)
    assert rules - {None} == {row["id"] for row in TABLE["rules"]}
    assert plans - {None} == set(TEXTS)


@pytest.mark.parametrize(
    ("lesion", "missing"),
    [
        (Lesion(), ("type",)),
        (Lesion("simple_cyst"), ("size_mm",)),
        (Lesion("simple_cyst", 20), ("menopause",)),
        (Lesion("hemorrhagic_cyst"), ("size_mm", "menopause")),
        (Lesion("unilocular", 20), ("contour",)),
        (Lesion("unilocular", contour="smooth"), ("size_mm",)),
        (Lesion("multilocular"), ("contour", "color_score")),
        (Lesion("multilocular", contour="smooth", color_score="2"), ("size_mm",)),
        (Lesion("unilocular_solid"), ("papillary",)),
        (Lesion("bilocular_solid"), ("color_score",)),
        (Lesion("solid", contour="smooth"), ("color_score",)),
        (Lesion("solid", contour="smooth", color_score="2"), ("shadowing",)),
    ],
)
def test_what_is_missing_is_named_and_nothing_is_guessed(
    lesion: Lesion, missing: tuple[str, ...]
) -> None:
    found = categorize(lesion, LIMITS)
    assert found.missing == missing and found.category is None


def run(
    *lesions: dict[str, Any], age: int | None = None, **exam: Any
) -> tuple[dict[int, LesionResult], ExamResult]:
    """Assess lesions given by key; exam fields with "__" for the dot."""
    values = {key.replace("__", "."): value for key, value in exam.items()}
    for nid, read in enumerate(lesions, start=1):
        values |= {f"nodules.{nid}.{key}": value for key, value in read.items()}
    ids = list(range(1, len(lesions) + 1))
    return assess(values, ids, ONTO.standard.rules_version, LIMITS, TEXTS, age)


CYST = {"type": "simple_cyst", "size": {"length_mm": 20, "width_mm": 40}}
DERMOID = {"type": "dermoid", "size": {"length_mm": 20}}
ENDOMETRIOMA = {"type": "endometrioma", "size": {"length_mm": 20}}
SOLID_3 = {"type": "solid", "contour": "smooth", "color_score": "1"}
SOLID_5 = {"type": "solid", "contour": "irregular"}
pre = partial(run, exam__menopause="pre")


def test_the_largest_diameter_counts_wherever_it_is_dictated() -> None:
    lesions, exam = pre(CYST)
    assert lesions[1].rules == ["O2-SIMPLE", "M2-SIMPLE-PRE"]
    assert exam.computed_category == "2" and exam.management == TEXTS["M2-SIMPLE-PRE"]


def test_the_exam_waits_for_every_lesion_and_then_has_the_highest() -> None:
    _, waiting = pre(SOLID_5, {"type": "solid"})
    assert waiting.computed_category is None and not waiting.complete
    assert waiting.missing == ["nodules.2.contour", "nodules.2.color_score"]
    _, exam = pre(CYST, SOLID_5)
    assert exam.computed_category == "5" and exam.management is None and exam.complete


def test_lesions_of_one_category_keep_their_own_management() -> None:
    _, same = pre(DERMOID, DERMOID)
    assert same.management == TEXTS["M2-DERMOID-SMALL"]
    _, both = pre(CYST, DERMOID, SOLID_3 | {"type": "follicle", "size": {"length_mm": 10}})
    assert both.management == (
        f"Tổn thương 1: {TEXTS['M2-SIMPLE-PRE']} Tổn thương 2: {TEXTS['M2-DERMOID-SMALL']}"
    )


def test_without_menopause_the_management_that_needs_it_is_not_printed() -> None:
    _, exam = run(CYST)
    assert exam.computed_category == "2" and exam.management is None
    assert exam.notices == [Notice.MANAGEMENT_NEEDS_MENOPAUSE]
    # beside a lesion whose management is known, the exam prints neither
    assert run(CYST, DERMOID)[1].management is None


@pytest.mark.parametrize(
    ("age", "plan"),
    [
        (50, "M2-ENDOMETRIOMA-PRE"),
        (51, "M2-ENDOMETRIOMA-POST"),
        (None, None),
    ],
)
def test_age_stands_in_only_for_an_uncertain_menopause(age: int | None, plan: str | None) -> None:
    lesions, exam = run(ENDOMETRIOMA, age=age, exam__menopause="uncertain")
    assert lesions[1].rules == ["O2-CLASSIC", *([plan] if plan else [])]
    assert (Notice.MENOPAUSE_FROM_AGE in exam.notices) is (age is not None)
    # the uterus is absent and nobody said more
    absent = run(ENDOMETRIOMA, age=age, uterus__status="absent")[0]
    assert absent[1].rules == lesions[1].rules
    # not mentioned at all: asked, never derived
    assert run(ENDOMETRIOMA, age=age)[0][1].rules == ["O2-CLASSIC"]
    # what the physician said wins over the age
    said = run(ENDOMETRIOMA, age=70, exam__menopause="pre")[0]
    assert said[1].rules == ["O2-CLASSIC", "M2-ENDOMETRIOMA-PRE"]


def test_a_hemorrhagic_cyst_late_after_menopause_has_no_category() -> None:
    read = {"type": "hemorrhagic_cyst", "size": {"length_mm": 40}}
    early = run(read, age=54, exam__menopause="uncertain")[1]
    assert early.computed_category == "2"
    late = run(read, age=55, exam__menopause="uncertain")[1]
    assert late.computed_category is None and not late.complete
    assert Notice.HEMORRHAGIC_LATE in late.notices
    unclear = run(read, exam__menopause="post")[1]
    assert unclear.missing == ["exam.menopause"] and unclear.notices == [Notice.MENOPAUSE_YEARS]


def test_category_1_needs_the_statement_and_both_ovaries() -> None:
    assert run(**NORMAL)[1].computed_category == "1"
    for path in NORMAL:
        exam = run(**{**NORMAL, path: None})[1]
        assert exam.computed_category is None and exam.missing == [path.replace("__", ".")]
    one = run(**{**NORMAL, "ovary_left__status": "not_seen"})[1]
    assert one.computed_category == "1"
    other = run(**{**NORMAL, "ovary_left__status": "other"})[1]
    assert other.computed_category is None and other.notices == [Notice.OVARY_ABNORMAL]
    lesion = run(**{**NORMAL, "ovary_left__status": "lesion"})[1]
    assert lesion.computed_category is None and lesion.notices == [Notice.LESION_NOT_DESCRIBED]


def test_ovaries_not_seen_are_not_applicable_and_never_category_0() -> None:
    unseen = {**NORMAL, "ovary_right__status": "not_seen", "ovary_left__status": "absent"}
    exam = run(**unseen)[1]
    assert not exam.applicable and exam.computed_category is None
    # the physician says the exam was not adequate: now it is 0
    assert run(**unseen, exam__inadequate=True)[1].computed_category == "0"


def test_an_inadequate_exam_never_hides_a_lesion_that_has_a_category() -> None:
    assert run({"type": "solid"}, exam__inadequate=True)[1].computed_category == "0"
    _, exam = run(SOLID_5, exam__inadequate=True)
    assert exam.computed_category == "5" and exam.notices == [Notice.INADEQUATE_WITH_CATEGORY]
    _, partly = run(SOLID_5, {"type": "solid"}, exam__inadequate=True)
    assert partly.computed_category is None


@pytest.mark.parametrize("amount", ["small", "moderate", "large"])
def test_ascites_raises_3_and_4_and_only_reminds_below(amount: str) -> None:
    _, raised = pre(SOLID_3, peritoneum__ascites=amount)
    assert raised.computed_category == "5" and raised.rules == ["O5-ASCITES"]
    assert raised.management is None  # that of category 5
    _, low = pre(CYST, peritoneum__ascites=amount)
    assert low.computed_category == "2" and low.notices == [Notice.ASCITES_LOW_RISK]
    assert low.awaiting_review == ["P1"]
    _, other = pre(SOLID_3, peritoneum__ascites=amount, peritoneum__other_cause=True)
    assert other.computed_category == "3"


def test_a_little_fluid_raises_nothing() -> None:
    for amount in ("none", "physiologic"):
        assert pre(SOLID_3, peritoneum__ascites=amount)[1].computed_category == "3"


def test_peritoneal_nodules_raise_any_lesion_and_are_no_category_alone() -> None:
    _, exam = pre(CYST, peritoneum__nodules="present")
    assert exam.computed_category == "5" and exam.rules == ["O5-PERITONEAL-NODULES"]
    alone = run(**NORMAL, peritoneum__nodules="present")[1]
    assert alone.computed_category is None and alone.notices == [Notice.NODULES_WITHOUT_LESION]


def test_a_lesion_still_incomplete_does_not_hold_back_category_5() -> None:
    open_ = {"type": "solid"}  # its category waits for more
    for lesions in ([open_], [CYST, open_], [open_, CYST]):
        _, exam = pre(*lesions, peritoneum__nodules="present")
        assert exam.computed_category == "5" and exam.rules == ["O5-PERITONEAL-NODULES"]
        assert exam.management is None  # that of category 5
        assert exam.missing  # what the lesion lacks is still asked
    for lesions in ([SOLID_3, open_], [open_, SOLID_3]):
        _, exam = pre(*lesions, peritoneum__ascites="moderate")
        assert exam.computed_category == "5" and exam.rules == ["O5-ASCITES"]


def test_an_incomplete_lesion_waits_where_nothing_makes_the_exam_a_5() -> None:
    open_ = {"type": "solid"}
    for more in (
        {},
        {"peritoneum__nodules": "none"},
        {"peritoneum__nodules": "present", "peritoneum__other_cause": True},
        {"peritoneum__ascites": "moderate"},  # beside a 2 the open lesion decides
    ):
        _, exam = pre(CYST, open_, **more)
        assert exam.computed_category is None and not exam.complete and exam.notices == []
    # the physician's "inadequate" stands while no lesion has a category
    _, zero = pre(open_, peritoneum__nodules="present", exam__inadequate=True)
    assert zero.computed_category == "0"


def test_a_follicle_read_as_a_cyst_waits_for_review() -> None:
    small = {"type": "follicle", "size": {"length_mm": 20}}
    assert pre(small)[1].awaiting_review == []
    assert run(small, exam__menopause="post_late")[1].awaiting_review == ["P2"]
    assert {"P1", "P2"} == {row["id"] for row in TABLE["awaiting_review"]}


def test_a_statement_against_the_lesions_is_a_notice() -> None:
    _, exam = pre(SOLID_5, adnexa__lesion="none")
    assert exam.computed_category == "5" and exam.notices == [Notice.LESION_CONTRADICTED]


def test_every_notice_has_a_text() -> None:
    assert set(NOTICE_TEXTS) == set(Notice)
