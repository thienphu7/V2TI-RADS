"""The O-RADS ultrasound table for one lesion, and its management (v2022)."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

POST = ("post", "post_early", "post_late")
SIMPLE = ("follicle", "simple_cyst")
CLASSIC = ("dermoid", "endometrioma")
EXTRAOVARIAN = ("paraovarian_cyst", "inclusion_cyst", "hydrosalpinx")
MENOPAUSE = "menopause"  # the one input that belongs to the patient, not to the lesion


class Notice(StrEnum):
    """What the physician is told beside the category."""

    MENOPAUSE_FROM_AGE = "MENOPAUSE_FROM_AGE"
    HEMORRHAGIC_LATE = "HEMORRHAGIC_LATE"
    MENOPAUSE_YEARS = "MENOPAUSE_YEARS"
    CORPUS_LUTEUM_AFTER_MENOPAUSE = "CORPUS_LUTEUM_AFTER_MENOPAUSE"
    MANAGEMENT_NEEDS_MENOPAUSE = "MANAGEMENT_NEEDS_MENOPAUSE"
    LESION_NOT_DESCRIBED = "LESION_NOT_DESCRIBED"
    LESION_CONTRADICTED = "LESION_CONTRADICTED"
    OVARIES_NOT_SEEN = "OVARIES_NOT_SEEN"
    OVARY_ABNORMAL = "OVARY_ABNORMAL"
    INADEQUATE_WITH_CATEGORY = "INADEQUATE_WITH_CATEGORY"
    NODULES_WITHOUT_LESION = "NODULES_WITHOUT_LESION"
    ASCITES_LOW_RISK = "ASCITES_LOW_RISK"


@dataclass(frozen=True)
class Limits:
    """The size and age limits of the standard, from the pack."""

    physiologic_mm: float
    watch_mm: float
    large_mm: float
    menopause_age: float
    late_menopause_age: float

    @classmethod
    def of_pack(cls, raw: Mapping[str, Any]) -> "Limits":
        """The ``thresholds`` block of the pack's ontology."""
        return cls(**{key: float(value) for key, value in raw["thresholds"].items()})


@dataclass(frozen=True)
class Lesion:
    """What the table reads of one lesion; None = not known."""

    type: str | None = None
    size_mm: float | None = None  # the largest diameter
    contour: str | None = None
    papillary: str | None = None
    color_score: str | None = None
    shadowing: str | None = None
    menopause: str | None = None  # pre, post, post_early or post_late

    def missing(self, *names: str) -> tuple[str, ...]:
        """Which of these inputs are not known."""
        return tuple(n for n in names if getattr(self, n) is None)


@dataclass(frozen=True)
class Found:
    """A category with its row, or what is still missing."""

    category: str | None = None
    rule: str | None = None
    missing: tuple[str, ...] = ()
    notice: Notice | None = None


def _by_size(lesion: Lesion, limits: Limits, small: str, large: str) -> Found:
    """Category 2 below the large limit, 3 from it on."""
    if lesion.size_mm is None:
        return Found(missing=("size_mm",))
    return Found("2", small) if lesion.size_mm < limits.large_mm else Found("3", large)


def _simple(lesion: Lesion, limits: Limits) -> Found:
    if lesion.size_mm is None or lesion.size_mm > limits.physiologic_mm:
        return _by_size(lesion, limits, "O2-SIMPLE", "O3-SIMPLE")
    if lesion.menopause is None:
        return Found(missing=(MENOPAUSE,))
    return Found("1", "O1-FOLLICLE") if lesion.menopause == "pre" else Found("2", "O2-SIMPLE-SMALL")


def _corpus_luteum(lesion: Lesion) -> Found:
    if lesion.menopause is None:
        return Found(missing=(MENOPAUSE,))
    if lesion.menopause == "pre":
        return Found("1", "O1-CORPUS-LUTEUM")
    return Found(notice=Notice.CORPUS_LUTEUM_AFTER_MENOPAUSE)


def _hemorrhagic(lesion: Lesion, limits: Limits) -> Found:
    """Typical only before menopause and in its first 5 years."""
    if lesion.menopause == "post_late":
        return Found(notice=Notice.HEMORRHAGIC_LATE)
    if lesion.menopause in (None, "post"):  # how long ago decides
        unclear = Notice.MENOPAUSE_YEARS if lesion.menopause else None
        return Found(missing=(*lesion.missing("size_mm"), MENOPAUSE), notice=unclear)
    return _by_size(lesion, limits, "O2-HEMORRHAGIC", "O3-HEMORRHAGIC")


def _cyst(lesion: Lesion, limits: Limits) -> Found:
    """One or two locules, no solid component."""
    if lesion.contour is None:
        return Found(missing=("contour",))
    if lesion.contour == "smooth":
        return _by_size(lesion, limits, "O2-SMOOTH", "O3-SMOOTH")
    if lesion.type == "unilocular":
        return Found("3", "O3-UNILOCULAR-IRREGULAR")
    return Found("4", "O4-BILOCULAR-IRREGULAR")


def _multilocular(lesion: Lesion, limits: Limits) -> Found:
    if lesion.contour == "irregular":
        return Found("4", "O4-MULTILOCULAR-IRREGULAR")
    if missing := lesion.missing("contour", "color_score"):
        return Found(missing=missing)
    if lesion.color_score == "4":
        return Found("4", "O4-MULTILOCULAR-FLOW")
    if lesion.size_mm is None:
        return Found(missing=("size_mm",))
    if lesion.size_mm >= limits.large_mm:
        return Found("4", "O4-MULTILOCULAR-LARGE")
    return Found("3", "O3-MULTILOCULAR")


def _with_solid_part(lesion: Lesion) -> Found:
    if lesion.type == "unilocular_solid":
        if lesion.papillary is None:
            return Found(missing=("papillary",))
        many = lesion.papillary == "ge4"
        return Found("5", "O5-PAPILLARY") if many else Found("4", "O4-UNILOCULAR-SOLID")
    if lesion.color_score is None:
        return Found(missing=("color_score",))
    flow = lesion.color_score in ("3", "4")
    return Found("5", "O5-LOCULAR-SOLID") if flow else Found("4", "O4-LOCULAR-SOLID")


def _solid(lesion: Lesion) -> Found:
    if lesion.contour == "irregular":
        return Found("5", "O5-SOLID-IRREGULAR")
    if missing := lesion.missing("contour", "color_score"):
        return Found(missing=missing)
    if lesion.color_score == "1":
        return Found("3", "O3-SOLID-NO-FLOW")
    if lesion.color_score == "4":
        return Found("5", "O5-SOLID-FLOW")
    if lesion.shadowing is None:
        return Found(missing=("shadowing",))
    shadow = lesion.shadowing == "present"
    return Found("3", "O3-SOLID-SHADOWING") if shadow else Found("4", "O4-SOLID")


def categorize(lesion: Lesion, limits: Limits) -> Found:
    """The category of one lesion; inputs the table does not read are not asked for."""
    kind = lesion.type
    if kind is None:
        return Found(missing=("type",))
    if kind in EXTRAOVARIAN:
        return Found("2", "O2-EXTRAOVARIAN")
    if kind in SIMPLE:
        return _simple(lesion, limits)
    if kind in CLASSIC:
        return _by_size(lesion, limits, "O2-CLASSIC", "O3-CLASSIC")
    if kind == "corpus_luteum":
        return _corpus_luteum(lesion)
    if kind == "hemorrhagic_cyst":
        return _hemorrhagic(lesion, limits)
    if kind in ("unilocular", "bilocular"):
        return _cyst(lesion, limits)
    if kind == "multilocular":
        return _multilocular(lesion, limits)
    return _solid(lesion) if kind == "solid" else _with_solid_part(lesion)


def _simple_management(lesion: Lesion, limits: Limits, size: float) -> str | None:
    if lesion.menopause is None:
        return None
    if lesion.menopause == "pre" and size <= limits.watch_mm:
        return "M2-SIMPLE-PRE"
    if lesion.menopause != "pre" and size <= limits.physiologic_mm:
        return "M2-SIMPLE-POST-SMALL"
    return "M2-SIMPLE"


def management(lesion: Lesion, category: str, limits: Limits) -> str | None:
    """The pack's management row, where the text depends on more than the category.

    None: the category's own text applies, or menopause is not known (``needs_menopause``).
    """
    kind, size, pre = lesion.type, lesion.size_mm or 0, lesion.menopause == "pre"
    if category == "3" and kind == "solid":
        return "M3-SOLID"
    if category != "2":
        return None
    if kind in EXTRAOVARIAN:
        return "M2-EXTRAOVARIAN"
    if kind == "dermoid":
        return "M2-DERMOID-SMALL" if size <= limits.physiologic_mm else "M2-DERMOID"
    if kind in SIMPLE:
        return _simple_management(lesion, limits, size)
    if kind in ("unilocular", "bilocular") and size > limits.physiologic_mm:
        return "M2-SMOOTH"
    if lesion.menopause is None:
        return None
    if kind in ("unilocular", "bilocular"):
        return "M2-SMOOTH-PRE-SMALL" if pre else "M2-SMOOTH-POST-SMALL"
    if kind == "endometrioma":
        return "M2-ENDOMETRIOMA-PRE" if pre else "M2-ENDOMETRIOMA-POST"
    if not pre:
        return "M2-HEMORRHAGIC-POST"
    return "M2-HEMORRHAGIC-PRE-SMALL" if size <= limits.watch_mm else "M2-HEMORRHAGIC-PRE"
