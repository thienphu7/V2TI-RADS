"""The LI-RADS algorithm for one observation: steps, table, ancillary features (v2018)."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

LADDER = ("LR-1", "LR-2", "LR-3", "LR-4", "LR-5")
# what the radiologist concludes before the table is looked at (p. 8)
JUDGED = {
    "not_categorizable": ("LR-NC", "L-NC"),
    "tumor_in_vein": ("LR-TIV", "L-TIV"),
    "definitely_benign": ("LR-1", "L-1"),
    "probably_benign": ("LR-2", "L-2"),
    "malignant_not_hcc": ("LR-M", "L-M"),
}
# a major feature that is present; "unclear" counts as absent (p. 8)
PRESENT = {"washout": "nonperipheral", "capsule": "enhancing", "growth": "threshold"}


class Notice(StrEnum):
    """What the physician is told beside the category."""

    NO_RISK = "NO_RISK"
    EXCLUDED_CAUSE = "EXCLUDED_CAUSE"
    UNDER_AGE = "UNDER_AGE"
    LESION_NOT_DESCRIBED = "LESION_NOT_DESCRIBED"
    LESION_CONTRADICTED = "LESION_CONTRADICTED"
    # of one observation
    TREATED = "TREATED"
    PROVEN = "PROVEN"
    GROWTH_MEASURED_ABOVE = "GROWTH_MEASURED_ABOVE"
    GROWTH_MEASURED_BELOW = "GROWTH_MEASURED_BELOW"
    ANCILLARY_UP_POSSIBLE = "ANCILLARY_UP_POSSIBLE"
    ANCILLARY_DOWN_POSSIBLE = "ANCILLARY_DOWN_POSSIBLE"
    ANCILLARY_NOT_APPLIED = "ANCILLARY_NOT_APPLIED"


@dataclass(frozen=True)
class Limits:
    """The limits of the standard, from the pack."""

    small_mm: float
    large_mm: float
    growth_percent: float
    growth_months: int
    min_age: int

    @classmethod
    def of_pack(cls, raw: Mapping[str, Any]) -> "Limits":
        """The ``thresholds`` block of the pack's ontology."""
        return cls(**raw["thresholds"])


@dataclass(frozen=True)
class Observation:
    """What the algorithm reads of one observation; None = not known."""

    size_mm: float | None = None  # the largest diameter
    judgement: str | None = None
    aphe: str | None = None
    washout: str | None = None
    capsule: str | None = None
    growth: str | None = None
    targetoid: bool = False  # any targetoid sign
    lrm_other: bool = False  # any other sign of malignancy that is not HCC
    favors_malignant: bool = False  # any ancillary feature of each kind
    favors_benign: bool = False
    ancillary_choice: str | None = None


@dataclass(frozen=True)
class Found:
    """A category with its rows, or what is still missing."""

    category: str | None = None
    rules: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    notice: Notice | None = None


def _cell(o: Observation, size: float, limits: Limits) -> tuple[str, str]:
    """One cell of the diagnostic table (p. 8), every feature known."""
    count = sum(getattr(o, key) == value for key, value in PRESENT.items())
    if o.aphe != "nonrim":
        if size < limits.large_mm:
            return ("LR-4", "T-NONE-SMALL-2") if count >= 2 else ("LR-3", "T-NONE-SMALL-0")
        return ("LR-4", "T-NONE-LARGE-1") if count else ("LR-3", "T-NONE-LARGE-0")
    if size < limits.small_mm:
        return ("LR-4", "T-APHE-SMALL-1") if count else ("LR-3", "T-APHE-SMALL-0")
    if size >= limits.large_mm:
        return ("LR-5", "T-APHE-LARGE-1") if count else ("LR-4", "T-APHE-LARGE-0")
    if count == 0:
        return "LR-3", "T-APHE-MID-0"
    if count >= 2:
        return "LR-5", "T-APHE-MID-2"
    if o.capsule == PRESENT["capsule"]:
        return "LR-4", "T-APHE-MID-CAPSULE"
    growth = o.growth == PRESENT["growth"]
    return "LR-5", "T-APHE-MID-GROWTH" if growth else "T-APHE-MID-WASHOUT"


def _table(o: Observation, limits: Limits) -> Found:
    """The diagnostic table, or the inputs that could still change its answer.

    Washout is always needed: a peripheral one would be a sign of LR-M.
    """
    size = o.size_mm
    missing = [key for key in ("size_mm", "aphe", "washout") if getattr(o, key) is None]
    open_ = [key for key in ("capsule", "growth") if getattr(o, key) is None]
    if missing or size is None:
        return Found(missing=(*missing, *open_))
    least = replace(o, capsule=o.capsule or "none", growth=o.growth or "none")
    most = replace(o, capsule=o.capsule or PRESENT["capsule"], growth=o.growth or PRESENT["growth"])
    category, rule = _cell(least, size, limits)
    # features only ever raise the category, so the two ends decide
    if _cell(most, size, limits)[0] != category:
        return Found(missing=tuple(open_))
    return Found(category, (rule,))


def _signs_of_lrm(o: Observation) -> str | None:
    """The targetoid sign that makes it LR-M (p. 22)."""
    if o.aphe == "rim":
        return "L-M-RIM"
    if o.washout == "peripheral":
        return "L-M-WASHOUT"
    return "L-M-TARGETOID" if o.targetoid else None


def _adjusted(o: Observation, found: Found) -> Found:
    """Ancillary features: one step, when the radiologist chooses it, never up to LR-5 (p. 9)."""
    if found.category not in LADDER:
        return found
    at = LADDER.index(found.category)
    can_go_up = o.favors_malignant and not o.favors_benign and at < LADDER.index("LR-4")
    can_go_down = o.favors_benign and not o.favors_malignant and at > 0
    if o.ancillary_choice == "up" and can_go_up:
        return Found(LADDER[at + 1], (*found.rules, "AF-UP"))
    if o.ancillary_choice == "down" and can_go_down:
        return Found(LADDER[at - 1], (*found.rules, "AF-DOWN"))
    if o.ancillary_choice in ("up", "down"):
        return replace(found, notice=Notice.ANCILLARY_NOT_APPLIED)
    if o.ancillary_choice is None and can_go_up:
        return replace(found, notice=Notice.ANCILLARY_UP_POSSIBLE)
    if o.ancillary_choice is None and can_go_down:
        return replace(found, notice=Notice.ANCILLARY_DOWN_POSSIBLE)
    return found


def categorize(o: Observation, limits: Limits) -> Found:
    """The category of an untreated observation, in the order of the algorithm (p. 8)."""
    if o.judgement in JUDGED:
        category, rule = JUDGED[o.judgement]
        return _adjusted(o, Found(category, (rule,)))
    if rule_m := _signs_of_lrm(o):
        return Found("LR-M", (rule_m,))
    found = _table(o, limits)
    if o.lrm_other and found.category not in (None, "LR-5"):
        return Found("LR-M", ("L-M-OTHER",))  # only what does not meet LR-5 (p. 22)
    return _adjusted(o, found)
