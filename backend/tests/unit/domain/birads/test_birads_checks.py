"""BI-RADS: nothing is computed; what does not fit together is said."""

from typing import Any

import pytest

from app.domain.birads.checks import Notice, assess
from app.messages.birads import NOTICE_TEXTS


def run(values: dict[str, Any], ids: tuple[int, ...] = (), letters: bool = True) -> Any:
    lesions, exam = assess(values, ids, "x", letters=letters)
    assert exam.computed_category is None and exam.category is None
    assert all(r.category is None and r.complete for r in lesions.values())
    return exam


def notices(values: dict[str, Any], *ids: int, letters: bool = True) -> list[str]:
    return list(run({"impression.category": "2", **values}, ids, letters).notices)


def test_every_notice_has_a_text() -> None:
    assert set(NOTICE_TEXTS) == {n.value for n in Notice}


def test_the_category_is_asked_for_never_inferred() -> None:
    exam = run({"breast_right.category": "4A", "breast_left.category": "2"})
    assert (exam.complete, exam.missing) == (False, ["impression.category"])
    assert run({"impression.category": "4A"}).complete


def test_category_1_has_no_finding() -> None:
    assert notices({"impression.category": "1"}) == []
    assert notices({"impression.category": "1"}, 1) == ["CATEGORY_1_WITH_FINDING"]
    left = {"breast_left.category": "1", "nodules.1.side": "right"}
    assert notices(left, 1) == []
    for side in ("left", "bilateral"):
        assert notices({**left, "nodules.1.side": side}, 1) == ["CATEGORY_1_WITH_FINDING"]


def test_a_4_without_its_letter_is_asked_about_in_mammography_only() -> None:
    four = {"impression.category": "4"}
    assert notices(four) == ["FOUR_WITHOUT_LETTER"]
    assert notices(four, letters=False) == []
    assert notices({"impression.category": "4B"}) == []


@pytest.mark.parametrize(
    ("breast", "exam", "above"),
    [
        ("4A", "2", True), ("5", "4C", True), ("4B", "4A", True), ("2", "1", True),
        ("2", "4A", False), ("2", "2", False), ("4C", "4", False), ("4", "4A", False),
        ("5", "4", True), ("6", "2", False), ("0", "2", False), ("5", "0", False),
        ("5", "6", False),
    ],
)  # fmt: skip
def test_a_breast_above_the_exam(breast: str, exam: str, above: bool) -> None:
    values = {"breast_right.category": breast, "impression.category": exam}
    assert ("BREAST_ABOVE_EXAM" in notices(values, letters=False)) is above


def test_what_is_said_about_lesions_must_fit_what_is_described() -> None:
    assert notices({"breast.lesion": "present"}) == ["LESION_NOT_DESCRIBED"]
    assert notices({"breast.lesion": "none"}, 1) == ["LESION_CONTRADICTED"]
