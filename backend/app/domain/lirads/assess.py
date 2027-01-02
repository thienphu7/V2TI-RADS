"""From the effective values of a case to the LI-RADS result of each observation."""

import calendar
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.domain.common.dates import parse_date
from app.domain.lirads.observation import (
    PRESENT,
    Limits,
    Notice,
    Observation,
    categorize,
)
from app.schemas.findings import FieldValue
from app.schemas.rads_result import ExamResult, LesionResult

Values = Mapping[str, FieldValue]
RISK, EXCLUDED = "exam.risk", "exam.excluded_cause"
STATEMENT = "liver.observation"
# the reading no physician has approved yet (`awaiting_review` of the pack): 19-20 mm
BETWEEN_COLUMNS = "P1"
_NOT_CATEGORIZED = {"treated": Notice.TREATED, "proven": Notice.PROVEN}


@dataclass(frozen=True)
class Rules:
    """What the pack says: limits, and the order of concern for the case list."""

    version: str
    limits: Limits
    concern: Mapping[str, int]
    no_lesion_management: str

    @classmethod
    def of_pack(cls, raw: Mapping[str, Any]) -> "Rules":
        """From the pack's ontology as it is written."""
        table = raw["assessment"]
        return cls(
            version=raw["standard"]["rules_version"],
            limits=Limits.of_pack(raw),
            concern={c["code"]: c["concern"] for c in table["categories"]},
            no_lesion_management=table["no_lesion"]["management"],
        )


@dataclass(frozen=True)
class Growth:
    """Growth measured from two sizes and, when it is known, the time between them."""

    percent: float
    days: int | None = None
    within_limit: bool = False

    def reading(self, limits: Limits) -> str | None:
        """The value of the growth field it amounts to; None when the interval is not known."""
        if self.percent <= 0:
            return "none"
        if self.days is None:
            return "subthreshold" if self.percent < limits.growth_percent else None
        reached = self.within_limit and self.percent >= limits.growth_percent
        return "threshold" if reached else "subthreshold"


def _listed(values: Values, path: str) -> list[str]:
    value = values.get(path)
    return value if isinstance(value, list) else []


def _text(values: Values, path: str) -> str | None:
    value = values.get(path)
    return value if isinstance(value, str) and value else None


def _largest_mm(size: FieldValue) -> float | None:
    axes = size.values() if isinstance(size, dict) else ()
    numbers = [v for v in axes if isinstance(v, int | float) and not isinstance(v, bool) and v > 0]
    return max(numbers, default=None)


def _months_after(day: date, months: int) -> date:
    year, month = divmod(day.month - 1 + months, 12)
    year, month = day.year + year, month + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def measured_growth(
    now: float | None, before: float | None, prior: date | None, exam: date, limits: Limits
) -> Growth | None:
    """Growth of the largest diameter since the earlier CT or MRI (p. 20)."""
    if now is None or before is None:
        return None
    percent = round((now - before) / before * 100, 1)
    if prior is None or prior >= exam:
        return Growth(percent)
    within = exam <= _months_after(prior, limits.growth_months)
    return Growth(percent, (exam - prior).days, within)


def not_applicable(values: Values, age: int | None, limits: Limits) -> Notice | None:
    """Why LI-RADS does not cover this patient (p. 6), or None."""
    if age is not None and age < limits.min_age:
        return Notice.UNDER_AGE
    if _text(values, EXCLUDED):
        return Notice.EXCLUDED_CAUSE
    return Notice.NO_RISK if _listed(values, RISK) == ["none"] else None


def _lesion(values: Values, nid: int, exam_date: date, rules: Rules) -> LesionResult:
    prefix = f"nodules.{nid}."
    status = _text(values, prefix + "status")
    if status in _NOT_CATEGORIZED:  # described only
        return LesionResult(complete=True, notices=[_NOT_CATEGORIZED[status]])
    size = _largest_mm(values.get(prefix + "size"))
    growth = measured_growth(
        size,
        _largest_mm(values.get(prefix + "prior_size")),
        parse_date(_text(values, "exam.comparison_date") or ""),
        exam_date,
        rules.limits,
    )
    said = _text(values, prefix + "growth")
    measured = growth.reading(rules.limits) if growth else None
    capsule = _text(values, prefix + "capsule")
    used = said or measured  # the physician's word wins (owner decision, 2027-01-02)
    found = categorize(
        Observation(
            size_mm=size,
            judgement=_text(values, prefix + "judgement"),
            aphe=_text(values, prefix + "aphe"),
            washout=_text(values, prefix + "washout"),
            capsule=capsule,
            growth=used,
            targetoid=bool(_listed(values, prefix + "targetoid")),
            lrm_other=bool(_listed(values, prefix + "lrm_other")),
            favors_malignant=bool(_listed(values, prefix + "af_malignant"))
            or used == "subthreshold"
            or capsule == "nonenhancing",
            favors_benign=bool(_listed(values, prefix + "af_benign")),
            ancillary_choice=_text(values, prefix + "ancillary_choice"),
        ),
        rules.limits,
    )
    missing = [f"{prefix}{'size' if key == 'size_mm' else key}" for key in found.missing]
    if status is None:
        missing.insert(0, prefix + "status")
    if not _listed(values, RISK):
        missing.insert(0, RISK)
    notices = [found.notice] if found.notice and not missing else []
    threshold = PRESENT["growth"]
    if measured and said and (measured == threshold) != (said == threshold):
        above = measured == threshold
        notices.append(Notice.GROWTH_MEASURED_ABOVE if above else Notice.GROWTH_MEASURED_BELOW)
    measures = {} if growth is None else {"growth_percent": growth.percent}
    if growth and growth.days is not None:
        measures["growth_days"] = growth.days
    return LesionResult(
        category=None if missing else found.category,
        complete=not missing,
        missing=missing,
        rules=[] if missing else list(found.rules),
        measures=measures,
        notices=[str(n) for n in notices],
    )


def _between_columns(values: Values, nid: int, result: LesionResult, limits: Limits) -> bool:
    """A size the ACR table prints no column for decided the category."""
    size = _largest_mm(values.get(f"nodules.{nid}.size")) or 0
    from_table = any(rule.startswith("T-") for rule in result.rules)
    return from_table and limits.large_mm - 1 < size < limits.large_mm


def assess(
    values: Values, ids: Sequence[int], exam_date: date, rules: Rules, age: int | None = None
) -> tuple[dict[int, LesionResult], ExamResult]:
    """The result of each observation, and for the case list the one of most concern.

    LI-RADS has no category of the exam: ``computed_category`` is never printed as one.
    """
    if reason := not_applicable(values, age, rules.limits):
        exam = ExamResult(applicable=False, notices=[reason], rules_version=rules.version)
        return {nid: LesionResult() for nid in ids}, exam
    lesions = {nid: _lesion(values, nid, exam_date, rules) for nid in ids}
    said = values.get(STATEMENT)
    missing = list(dict.fromkeys(path for r in lesions.values() for path in r.missing))
    notices: list[str] = []
    if not ids and said != "none":
        missing.append(STATEMENT)
        if said == "present":
            notices.append(Notice.LESION_NOT_DESCRIBED)
    if ids and said == "none":
        notices.append(Notice.LESION_CONTRADICTED)
    found = [r for r in lesions.values() if r.category]
    worst = max(found, key=lambda r: rules.concern[r.category or ""], default=None)
    review = any(_between_columns(values, nid, r, rules.limits) for nid, r in lesions.items())
    return lesions, ExamResult(
        computed_category=worst.category if worst and not missing else None,
        complete=not missing,
        management=rules.no_lesion_management if not ids and said == "none" else None,
        missing=missing,
        notices=notices,
        rules=(worst.rules if worst else [] if ids else ["NO-OBSERVATION"]) if not missing else [],
        awaiting_review=[BETWEEN_COLUMNS] if review else [],
        rules_version=rules.version,
    )
