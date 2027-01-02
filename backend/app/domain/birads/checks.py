"""What is checked beside the BI-RADS category a physician chooses."""

from collections.abc import Mapping, Sequence
from enum import StrEnum

from app.schemas.findings import FieldValue
from app.schemas.rads_result import ExamResult, LesionResult

Values = Mapping[str, FieldValue]
CATEGORY = "impression.category"
STATEMENT = "breast.lesion"
SIDES = ("right", "left")
NEGATIVE, FOUR = "1", "4"
# final assessments from the lowest on; 0 and 6 are of another kind and are not compared (B-3)
_ORDER = ("1", "2", "3", "4", "4A", "4B", "4C", "5")


class Notice(StrEnum):
    """What the physician is told beside the category."""

    LESION_NOT_DESCRIBED = "LESION_NOT_DESCRIBED"
    LESION_CONTRADICTED = "LESION_CONTRADICTED"
    CATEGORY_1_WITH_FINDING = "CATEGORY_1_WITH_FINDING"
    FOUR_WITHOUT_LETTER = "FOUR_WITHOUT_LETTER"
    BREAST_ABOVE_EXAM = "BREAST_ABOVE_EXAM"


def _text(values: Values, path: str) -> str | None:
    value = values.get(path)
    return value if isinstance(value, str) and value else None


def _above(breast: str | None, exam: str | None) -> bool:
    """Whether a breast is higher than the exam; "4" and its letters are the same height."""
    if breast not in _ORDER or exam not in _ORDER:
        return False
    if FOUR in (breast, exam) and breast[0] == exam[0]:
        return False
    return _ORDER.index(breast) > _ORDER.index(exam)


def _lesion_in(values: Values, ids: Sequence[int], side: str) -> bool:
    return any(values.get(f"nodules.{nid}.side") in (side, "bilateral") for nid in ids)


def assess(
    values: Values, ids: Sequence[int], rules_version: str, *, letters: bool
) -> tuple[dict[int, LesionResult], ExamResult]:
    """The exam without a computed category, and what does not fit.

    Args:
        values: Effective values of the case.
        ids: Ids of the lesions.
        rules_version: Of the pack.
        letters: Whether the form divides category 4 into 4A, 4B and 4C. The mammography summary
            form of the ACR does, the ultrasound one does not.
    """
    exam = _text(values, CATEGORY)
    breasts = {side: _text(values, f"breast_{side}.category") for side in SIDES}
    said = values.get(STATEMENT)
    notices: list[Notice] = []
    if said == "present" and not ids:
        notices.append(Notice.LESION_NOT_DESCRIBED)
    if said == "none" and ids:
        notices.append(Notice.LESION_CONTRADICTED)
    if (exam == NEGATIVE and ids) or any(
        breasts[side] == NEGATIVE and _lesion_in(values, ids, side) for side in SIDES
    ):
        notices.append(Notice.CATEGORY_1_WITH_FINDING)
    if letters and FOUR in (exam, *breasts.values()):
        notices.append(Notice.FOUR_WITHOUT_LETTER)
    if any(_above(category, exam) for category in breasts.values()):
        notices.append(Notice.BREAST_ABOVE_EXAM)
    return {nid: LesionResult(complete=True) for nid in ids}, ExamResult(
        complete=exam is not None,
        missing=[] if exam else [CATEGORY],
        notices=[str(n) for n in notices],
        rules_version=rules_version,
    )
