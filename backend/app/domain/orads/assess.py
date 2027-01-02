"""From the effective values of a case to the O-RADS result of each lesion and of the exam."""

from collections.abc import Mapping, Sequence

from app.domain.orads.lesion import (
    MENOPAUSE,
    SIMPLE,
    Lesion,
    Limits,
    Notice,
    categorize,
    management,
)
from app.messages.orads import MANAGEMENT_OF_LESION
from app.schemas.findings import FieldValue
from app.schemas.rads_result import ExamResult, LesionResult

Values = Mapping[str, FieldValue]
MENOPAUSE_PATH = "exam.menopause"
INADEQUATE = "exam.inadequate"
STATEMENT = "adnexa.lesion"
OVARIES = ("ovary_right.status", "ovary_left.status")
# rules no physician has approved yet (`awaiting_review` of the pack)
ASCITES_LOW_RISK, FOLLICLE_AS_CYST = "P1", "P2"


def _text(values: Values, path: str) -> str | None:
    value = values.get(path)
    return value if isinstance(value, str) and value else None


def menopause(values: Values, age: int | None, limits: Limits) -> tuple[str | None, bool]:
    """Menopause as dictated, and whether age had to stand in for it.

    Age is used only when the physician says it is uncertain, or says nothing and the uterus is
    absent (Governing Concepts 4).
    """
    said = _text(values, MENOPAUSE_PATH)
    unsure = said == "uncertain" or (said is None and values.get("uterus.status") == "absent")
    if not unsure:
        return said, False
    if age is None:
        return None, False
    if age <= limits.menopause_age:
        return "pre", True
    return ("post_late" if age >= limits.late_menopause_age else "post_early"), True


def _largest_mm(size: FieldValue) -> float | None:
    """The single largest diameter (Governing Concepts 7)."""
    axes = size.values() if isinstance(size, dict) else ()
    numbers = [v for v in axes if isinstance(v, int | float) and not isinstance(v, bool) and v > 0]
    return max(numbers, default=None)


def _lesion(values: Values, nid: int, status: str | None) -> Lesion:
    def read(key: str) -> str | None:
        return _text(values, f"nodules.{nid}.{key}")

    return Lesion(
        type=read("type"),
        size_mm=_largest_mm(values.get(f"nodules.{nid}.size")),
        contour=read("contour"),
        papillary=read("papillary"),
        color_score=read("color_score"),
        shadowing=read("shadowing"),
        menopause=status,
    )


def _path(nid: int, name: str) -> str:
    if name == MENOPAUSE:
        return MENOPAUSE_PATH
    return f"nodules.{nid}.{'size' if name == 'size_mm' else name}"


def _without_lesion(values: Values) -> tuple[str | None, list[str], list[Notice]]:
    """Category 1 needs the physician's word that there is no lesion, and a normal ovary."""
    if values.get("peritoneum.nodules") == "present":
        return None, [], [Notice.NODULES_WITHOUT_LESION]
    ovaries = [_text(values, path) for path in OVARIES]
    if values.get(STATEMENT) == "present" or "lesion" in ovaries:
        return None, [STATEMENT], [Notice.LESION_NOT_DESCRIBED]
    missing = [path for path in (STATEMENT, *OVARIES) if _text(values, path) is None]
    if missing:
        return None, missing, []
    if "other" in ovaries:
        return None, [], [Notice.OVARY_ABNORMAL]
    return "1", [], []


def _raised(
    values: Values, known: Sequence[str], category: str | None
) -> tuple[str | None, Notice | None]:
    """The rule that makes the exam a 5, or the notice shown instead (AC, category 5).

    ``known``: the categories of the lesions that have one. 5 is the highest, so a lesion still
    without one (``category`` None) does not hold it back.
    """
    if values.get("peritoneum.other_cause") is True:
        return None, None
    if values.get("peritoneum.nodules") == "present":
        return "O5-PERITONEAL-NODULES", None
    if values.get("peritoneum.ascites") not in ("small", "moderate", "large"):
        return None, None
    if {"3", "4"} & set(known):
        return "O5-ASCITES", None
    return None, Notice.ASCITES_LOW_RISK if category in ("1", "2") else None


def _exam_management(
    ids: Sequence[int], lesions: Mapping[int, LesionResult], category: str, texts: Mapping[str, str]
) -> str | None:
    """The management of the lesions that give the exam its category, when it is theirs alone."""
    found = [
        (index, next((texts[r] for r in lesions[nid].rules if r in texts), None))
        for index, nid in enumerate(ids, start=1)
        if lesions[nid].category == category
    ]
    known = [(index, text) for index, text in found if text]
    if len(known) < len(found):
        return None
    if len({text for _, text in known}) == 1:
        return known[0][1]
    return " ".join(MANAGEMENT_OF_LESION.format(index=i, text=text) for i, text in known) or None


def assess(
    values: Values,
    ids: Sequence[int],
    rules_version: str,
    limits: Limits,
    management_texts: Mapping[str, str],
    age: int | None = None,
) -> tuple[dict[int, LesionResult], ExamResult]:
    """The result of each lesion and of the exam, from the effective values.

    ``management_texts``: text by id of the pack's ``management_rows``.
    """
    status, from_age = menopause(values, age, limits)
    lesions: dict[int, LesionResult] = {}
    notices: list[Notice] = [Notice.MENOPAUSE_FROM_AGE] if from_age else []
    review: list[str] = []
    missing: list[str] = []
    for nid in ids:
        lesion = _lesion(values, nid, status)
        found = categorize(lesion, limits)
        plan = management(lesion, found.category, limits) if found.category else None
        if found.category == "2" and plan is None:
            notices.append(Notice.MANAGEMENT_NEEDS_MENOPAUSE)
        if found.notice:
            notices.append(found.notice)
        if lesion.type in SIMPLE[:1] and found.category not in (None, "1"):
            review.append(FOLLICLE_AS_CYST)
        lesions[nid] = LesionResult(
            category=found.category,
            complete=found.category is not None,
            missing=[_path(nid, name) for name in found.missing],
            rules=[rule for rule in (found.rule, plan) if rule],
        )
        missing += lesions[nid].missing
    known = [r.category for r in lesions.values() if r.category]
    applicable, category, rules = True, None, []
    if ids:
        if values.get(STATEMENT) == "none":
            notices.append(Notice.LESION_CONTRADICTED)
        if len(known) == len(ids):
            category = max(known)
            rules = next(r.rules for r in lesions.values() if r.category == category)
    elif all(values.get(path) in ("not_seen", "absent") for path in OVARIES) and (
        values.get(STATEMENT) == "none" and values.get(INADEQUATE) is not True
    ):
        applicable = False  # Governing Concepts 2: not applicable, not 0
        notices.append(Notice.OVARIES_NOT_SEEN)
    else:
        category, missing, found_notices = _without_lesion(values)
        notices += found_notices
        rules = ["NO-LESION"] if category else []
    if values.get(INADEQUATE) is True:
        if known:
            notices.append(Notice.INADEQUATE_WITH_CATEGORY)
        else:
            category, missing, rules = "0", [], ["INADEQUATE"]
    plan_text = _exam_management(ids, lesions, category, management_texts) if category else None
    rule, notice = _raised(values, known, category) if ids and category != "0" else (None, None)
    if notice:
        notices.append(notice)
        review.append(ASCITES_LOW_RISK)
    if rule and category != "5":
        category, rules, plan_text = "5", [rule], None
    return lesions, ExamResult(
        applicable=applicable,
        computed_category=category,
        complete=category is not None,
        management=plan_text,
        missing=list(dict.fromkeys(missing)),
        notices=[str(n) for n in dict.fromkeys(notices)],
        rules=rules,
        awaiting_review=sorted(set(review)),
        rules_version=rules_version,
    )
