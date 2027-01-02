"""The PI-RADS decision tables (v2.1, p. 11 and 16), and what is computed beside them."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.schemas.findings import FieldValue
from app.schemas.rads_result import ExamResult, LesionResult

Values = Mapping[str, FieldValue]
SUSPICIOUS = "prostate.suspicious_lesion"
TREATED = "exam.prior_treatment"
NOT_EVALUABLE = "x"
# the zones with a table of their own; for the others the physician says whose criteria apply
OWN_CRITERIA = ("peripheral", "transition")
# a central zone lesion read by another zone's criteria: the standard says so of the stroma only
CENTRAL_ZONE = "P1"
MAX_LESIONS = 4  # p. 12
# extraprostatic extension, most certain first: orders lesions of one category (p. 12)
_EXTENSION = ("definite", "indeterminate", "abuts")


class Notice(StrEnum):
    """What the physician is told beside the category."""

    PRIOR_TREATMENT = "PRIOR_TREATMENT"
    STAGING_ONLY = "STAGING_ONLY"
    T2W_NOT_EVALUABLE = "T2W_NOT_EVALUABLE"
    LESION_NOT_DESCRIBED = "LESION_NOT_DESCRIBED"
    LESION_CONTRADICTED = "LESION_CONTRADICTED"
    MORE_THAN_FOUR = "MORE_THAN_FOUR"


@dataclass(frozen=True)
class Scores:
    """What the tables read of one lesion; None = not known, "x" = not evaluable."""

    zone: str | None
    scored_as: str | None
    t2w: str | None
    dwi: str | None
    dce: str | None

    @property
    def criteria(self) -> str | None:
        """Whose table applies (p. 14)."""
        return self.zone if self.zone in OWN_CRITERIA else self.scored_as


@dataclass(frozen=True)
class Found:
    """What one table gives: a category with its row, or what is still missing."""

    category: str | None = None
    rule: str | None = None
    missing: tuple[str, ...] = ()
    notice: Notice | None = None


def _peripheral(s: Scores) -> Found:
    """DWI decides; an equivocal DWI is raised by a positive DCE (p. 11)."""
    if s.dwi != "3":
        return Found(s.dwi, f"PZ-{s.dwi}")
    if s.dce is None:
        return Found(missing=("dce",))
    if s.dce == "positive":
        return Found("4", "PZ-3-DCE")
    return Found("3", "PZ-3" if s.dce == "negative" else "PZ-3-NO-DCE")


def _transition(s: Scores) -> Found:
    """T2W decides; a high DWI raises a 2 or a 3 (p. 11)."""
    if s.t2w == NOT_EVALUABLE:
        return Found(missing=("t2w",), notice=Notice.T2W_NOT_EVALUABLE)
    if s.t2w == "2" and s.dwi in ("4", "5"):
        return Found("3", "TZ-2-DWI")
    if s.t2w == "3" and s.dwi == "5":
        return Found("4", "TZ-3-DWI")
    return Found(s.t2w, f"TZ-{s.t2w}")


def _without_dwi(s: Scores) -> Found:
    """T2W decides in both zones, with DCE for a 3; without DCE there is no category (p. 16)."""
    if s.dce == NOT_EVALUABLE:
        return Found(rule="STAGING-ONLY", notice=Notice.STAGING_ONLY)
    if s.t2w == NOT_EVALUABLE:
        return Found(missing=("t2w",), notice=Notice.T2W_NOT_EVALUABLE)
    if missing := tuple(key for key in ("t2w", "dce") if getattr(s, key) is None):
        return Found(missing=missing)
    if s.t2w == "3" and s.dce == "positive":
        return Found("4", "NO-DWI-3-DCE")
    return Found(s.t2w, f"NO-DWI-{s.t2w}")


def categorize(s: Scores) -> Found:
    """The category of one lesion; inputs the table does not read are not asked for."""
    if s.criteria is None:
        return Found(missing=("zone" if s.zone is None else "scored_as",))
    if s.dwi == NOT_EVALUABLE:
        return _without_dwi(s)
    needed = ("dwi",) if s.criteria == "peripheral" else ("t2w", "dwi")
    if missing := tuple(key for key in needed if getattr(s, key) is None):
        return Found(missing=missing)
    return _peripheral(s) if s.criteria == "peripheral" else _transition(s)


def _text(values: Values, path: str) -> str | None:
    value = values.get(path)
    return value if isinstance(value, str) and value else None


def _number(value: object) -> float | None:
    """A positive number, or None."""
    usable = isinstance(value, int | float) and not isinstance(value, bool) and value > 0
    return float(value) if usable else None  # type: ignore[arg-type]


def scores(values: Values, nid: int) -> Scores:
    """The scores of a lesion. Without contrast there is no DCE, also when nobody says so."""
    read = {
        key: _text(values, f"nodules.{nid}.{key}")
        for key in ("zone", "scored_as", "t2w", "dwi", "dce")
    }
    if read["dce"] is None and values.get("exam.protocol") == "bpmri":
        read["dce"] = NOT_EVALUABLE
    return Scores(**read)


def largest_mm(values: Values, nid: int) -> float:
    """Largest diameter of a lesion; 0 when it was not measured."""
    size = values.get(f"nodules.{nid}.size")
    axes = size.values() if isinstance(size, dict) else ()
    return max((mm for v in axes if (mm := _number(v))), default=0)


def index_order(
    values: Values, ids: Sequence[int], lesions: Mapping[int, LesionResult]
) -> list[int]:
    """Lesions from the index lesion on: category, extraprostatic extension, size (p. 12)."""

    def key(nid: int) -> tuple[int, int, float]:
        extension = _text(values, f"nodules.{nid}.epe")
        rank = _EXTENSION.index(extension) if extension in _EXTENSION else len(_EXTENSION)
        return -int(lesions[nid].category or 0), rank, -largest_mm(values, nid)

    return sorted(ids, key=key)


def measures(values: Values, volume_factor: float) -> dict[str, float]:
    """Prostate volume and PSA density, by the field each stands in for (p. 12).

    A volume the physician read wins over the one computed from the three diameters.
    """
    out: dict[str, float] = {}
    size = values.get("prostate.size")
    axes = [_number(v) for v in size.values()] if isinstance(size, dict) else []
    volume = _number(values.get("prostate.volume_ml"))
    known = [mm for mm in axes if mm is not None]
    if volume is None and len(known) == 3:
        volume = known[0] * known[1] * known[2] * volume_factor / 1000
        out["prostate.volume_ml"] = round(volume, 1)
    psa = _number(values.get("exam.psa_ng_ml"))
    if volume and psa and _number(values.get("prostate.psa_density")) is None:
        out["prostate.psa_density"] = round(psa / volume, 2)
    return out


def assess(
    values: Values, ids: Sequence[int], rules_version: str, volume_factor: float
) -> tuple[dict[int, LesionResult], ExamResult]:
    """The result of each lesion and of the exam, from the effective values.

    The exam has the category of its highest lesion, and none while one is incomplete.
    """
    computed = measures(values, volume_factor)
    if values.get(TREATED) is True:  # p. 24
        exam = ExamResult(
            applicable=False,
            notices=[Notice.PRIOR_TREATMENT],
            measures=computed,
            rules_version=rules_version,
        )
        return {nid: LesionResult() for nid in ids}, exam
    lesions: dict[int, LesionResult] = {}
    notices: list[str] = []
    review: list[str] = []
    for nid in ids:
        read = scores(values, nid)
        found = categorize(read)
        lesions[nid] = LesionResult(
            category=found.category,
            complete=found.category is not None,
            missing=[f"nodules.{nid}.{key}" for key in found.missing],
            rules=[found.rule] if found.rule else [],
        )
        if found.notice:
            notices.append(found.notice)
        if read.zone == "central" and found.category:
            review.append(CENTRAL_ZONE)
    said = values.get(SUSPICIOUS)
    missing = [path for r in lesions.values() for path in r.missing]
    if not ids and said != "none":
        missing.append(SUSPICIOUS)
        if said == "present":
            notices.append(Notice.LESION_NOT_DESCRIBED)
    if ids and said == "none":
        notices.append(Notice.LESION_CONTRADICTED)
    if len(ids) > MAX_LESIONS:
        notices.append(Notice.MORE_THAN_FOUR)
    complete = not missing and all(r.complete for r in lesions.values())
    highest = lesions[index_order(values, ids, lesions)[0]] if ids else None
    category = (highest.category if highest else "1") if complete else None  # p. 13
    return lesions, ExamResult(
        computed_category=category,
        complete=complete,
        missing=missing,
        notices=list(dict.fromkeys(notices)),
        rules=(highest.rules if highest else ["NO-LESION"]) if complete else [],
        awaiting_review=list(dict.fromkeys(review)),
        measures=computed,
        rules_version=rules_version,
    )
