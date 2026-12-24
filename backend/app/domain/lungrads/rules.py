"""ACR Lung-RADS numbers as data: thresholds from the pack ontology, logic in Python.

ADR 0012 §3: the numbers live in `data/forms/lungrads-*/ontology.yaml` (`standard`,
`thresholds`, `assessment.categories`, `assessment.upgrades`, `eligibility`, `measurements`)
and the logic in `assess.py`,
`table_2022.py` and `table_2026.py`. `rules_from_ontology` builds the rule set from the parsed
ontology (the caller reads the file: the domain does no I/O); `LUNGRADS_2022` (the
default) and `LUNGRADS_2026` are the rule sets of the two versions, and a unit test keeps each equal
to what its ontology says. Numbers the ontology
does not hold yet (P1 step down, S triggers, follow-up months, recommendations) stay here.
In v2022 every size boundary has a mean diameter (mm) and a volume (mm3) value; volume is used only
when no diameter was read (its note 4). v2026 has no volumes.
"""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from app.core.errors import AppError
from app.domain.lungrads.models import (
    Category,
    CoronaryCalcification,
    RecommendationKey,
    RuleId,
    SmokingStatus,
    ZeroReason,
)

# keys of LungRadsRules.size_thresholds = the ontology's threshold names
D4 = "d4"  # new solid 2|3; new or growing solid component 4A|4B
D6 = "d6"  # baseline solid 2|3, new solid 3|4A, part-solid size rows
D8 = "d8"  # solid 3|4A, new or growing solid 4A|4B, solid component 4A|4B
D10_JUXTAPLEURAL = "d10_juxtapleural"  # upper limit of a category 2 juxtapleural nodule
D15 = "d15"  # baseline solid 4A|4B
D30 = "d30"  # ground-glass 2|3
PET_CT_SOLID = "pet_ct_solid"  # solid nodule or solid component for which PET/CT is offered

# 12 months in days, counted as the longest (leap) year so a 12-month interval always fits
_DAYS_PER_MONTH = 366 / 12


class LungRadsOntologyError(AppError):
    """The pack ontology lacks a value the engine reads, or holds it in the wrong shape."""

    code = "LUNGRADS_ONTOLOGY_INVALID"


class SizeThreshold(BaseModel):
    """One size boundary: a mean diameter and, in v2022, the equivalent volume."""

    model_config = ConfigDict(frozen=True)

    mm: float
    mm3: float | None = None


class LungRadsRules(BaseModel):
    """Lung-RADS rule set used by the category engine."""

    model_config = ConfigDict(frozen=True)

    rules_version: str
    source: str
    size_thresholds: dict[str, SizeThreshold]
    growth_mm: float  # growth = mean diameter increase above this ...
    growth_inclusive: bool = False  # ... or equal to it (v2026) ...
    growth_mm3: float | None = None  # ... or, only volumes read, volume increase above this ...
    growth_window_days: int  # ... within 12 months
    category_order: tuple[Category, ...]  # lowest to highest lesion category
    step_down: dict[Category, Category]  # P1: one step below the size category
    four_x_eligible: tuple[Category, ...]  # categories a 4X suggestion may upgrade
    s_coronary_calcification: tuple[CoronaryCalcification, ...]
    aorta_dilated_mm: float  # ascending aorta >= this: dilated, suggests S ...
    aorta_aneurysm_mm: float  # ... >= this: aneurysm
    pulmonary_artery_dilated_mm: float  # pulmonary trunk >= this: dilated, suggests S
    uspstf_age: tuple[int, int]  # USPSTF 2021: age range, inclusive ...
    uspstf_pack_years: float  # ... at least this many pack-years ...
    uspstf_smoking_status: tuple[SmokingStatus, ...]  # ... smoking now or in the past ...
    uspstf_years_since_quit: float  # ... and, when quit, at most this many years ago
    follow_up_months: dict[RecommendationKey, tuple[int, int]]  # LDCT interval from this exam
    zero_recommendations: dict[ZeroReason, RecommendationKey]
    recommendations: dict[Category, RecommendationKey]

    def threshold(self, key: str) -> SizeThreshold:
        """Size boundary by ontology name (D4, D6, ...)."""
        return self.size_thresholds[key]

    def rank(self, category: Category) -> int:
        """Order of a lesion category (1 < 2 < 3 < 4A < 4B < 4X)."""
        return self.category_order.index(category)


# --- numbers the ontology does not hold yet ---------------------------------------------------

# P1, physician to confirm: stable nodule whose prior category is not 3 / 4A
STEP_DOWN = {
    Category.C2: Category.C2,
    Category.C3: Category.C2,
    Category.C4A: Category.C3,
    Category.C4B: Category.C4B,
}
# physician to confirm (proposal P6): S suggestion triggers, not yet checked against the ACR
# incidental findings papers
S_CORONARY_CALCIFICATION = (CoronaryCalcification.MODERATE, CoronaryCalcification.SEVERE)
FOLLOW_UP_MONTHS = {
    RecommendationKey.LDCT_1_3M: (1, 3),
    RecommendationKey.LDCT_3M: (3, 3),
    RecommendationKey.LDCT_6M: (6, 6),
    RecommendationKey.ANNUAL_LDCT: (12, 12),
    RecommendationKey.ANNUAL_LDCT_REFERRAL: (12, 12),
}
ZERO_RECOMMENDATIONS = {
    ZeroReason.COMPARISON_PENDING: RecommendationKey.COMPARISON_PRIOR,
    ZeroReason.NOT_FULLY_EVALUABLE: RecommendationKey.ADDITIONAL_IMAGING,
    ZeroReason.INFECTION: RecommendationKey.LDCT_1_3M,
    ZeroReason.CONSOLIDATION: RecommendationKey.LDCT_1_3M,
}
RECOMMENDATIONS = {
    Category.C1: RecommendationKey.ANNUAL_LDCT,
    Category.C2: RecommendationKey.ANNUAL_LDCT,
    Category.C3: RecommendationKey.LDCT_6M,
    Category.C4A: RecommendationKey.LDCT_3M,
    Category.C4B: RecommendationKey.DIAGNOSTIC_WORKUP,
    Category.C4X: RecommendationKey.DIAGNOSTIC_WORKUP,
}


# --- reading the parsed ontology --------------------------------------------------------------


def _get(data: Mapping[str, object], path: str) -> object:
    node: object = data
    for key in path.split("."):
        if not isinstance(node, Mapping) or key not in node:
            raise LungRadsOntologyError(f"Lung-RADS ontology has no `{path}`")
        node = node[key]
    return node


def _number(data: Mapping[str, object], path: str) -> float:
    value = _get(data, path)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise LungRadsOntologyError(f"Lung-RADS ontology `{path}` is not a number")
    return float(value)


def _text(data: Mapping[str, object], path: str) -> str:
    value = _get(data, path)
    if not isinstance(value, str):
        raise LungRadsOntologyError(f"Lung-RADS ontology `{path}` is not text")
    return value


def _mappings(data: Mapping[str, object], path: str) -> list[Mapping[str, object]]:
    value = _get(data, path)
    if not isinstance(value, Sequence) or not all(isinstance(v, Mapping) for v in value):
        raise LungRadsOntologyError(f"Lung-RADS ontology `{path}` is not a list of mappings")
    return list(value)


def _texts(data: Mapping[str, object], path: str) -> list[str]:
    value = _get(data, path)
    if (
        isinstance(value, str)
        or not isinstance(value, Sequence)
        or not all(isinstance(v, str) for v in value)
    ):
        raise LungRadsOntologyError(f"Lung-RADS ontology `{path}` is not a list of text")
    return list(value)


def _size_thresholds(data: Mapping[str, object]) -> dict[str, SizeThreshold]:
    """Every named threshold with a diameter (`d4` ... `pet_ct_solid`), its volume if any."""
    thresholds = _get(data, "thresholds")
    if not isinstance(thresholds, Mapping):
        raise LungRadsOntologyError("Lung-RADS ontology `thresholds` is not a mapping")
    return {
        str(name): SizeThreshold(
            mm=_number(data, f"thresholds.{name}.mm"),
            mm3=_number(data, f"thresholds.{name}.mm3") if "mm3" in value else None,
        )
        for name, value in thresholds.items()
        if isinstance(value, Mapping) and "mm" in value
    }


def _category_order(data: Mapping[str, object]) -> tuple[Category, ...]:
    """Lesion categories by the ontology's `rank`; 0 is an exam category only."""
    ranked = sorted(
        (_number(row, "rank"), Category(_text(row, "code")))
        for row in _mappings(data, "assessment.categories")
    )
    return tuple(category for _, category in ranked if category is not Category.C0)


def _four_x_eligible(data: Mapping[str, object]) -> tuple[Category, ...]:
    for row in _mappings(data, "assessment.upgrades"):
        if row.get("id") == RuleId.X_4X:
            return tuple(Category(code) for code in _texts(row, "from"))
    raise LungRadsOntologyError(f"Lung-RADS ontology has no upgrade `{RuleId.X_4X}`")


def _levels(data: Mapping[str, object], field: str) -> list[float]:
    """Lower bounds of a `measurements` field's levels, in order (dilated, aneurysm)."""
    measurements = _get(data, "measurements")
    entry = measurements.get(field) if isinstance(measurements, Mapping) else None
    if not isinstance(entry, Mapping):
        raise LungRadsOntologyError(f"Lung-RADS ontology has no `measurements` for `{field}`")
    return [_number(level, "min") for level in _mappings(entry, "levels")]


def rules_from_ontology(data: Mapping[str, object]) -> LungRadsRules:
    """Build the rule set from the parsed pack ontology (its YAML mapping).

    Args:
        data: The parsed `ontology.yaml` of the Lung-RADS form pack.

    Returns:
        The rule set: the ontology's numbers, and the engine's own where it has none.

    Raises:
        LungRadsOntologyError: If a value the engine reads is missing or not a number.
    """
    growth = _get(data, "thresholds.growth")
    inclusive = isinstance(growth, Mapping) and "mm_ge" in growth
    volume = isinstance(growth, Mapping) and "mm3_gt" in growth
    aorta = _levels(data, "aorta.ascending_diameter_mm")
    artery = _levels(data, "pulmonary_artery.diameter_mm")
    if len(aorta) < 2 or not artery:
        raise LungRadsOntologyError("Lung-RADS ontology `measurements` lacks a vessel level")
    return LungRadsRules(
        rules_version=_text(data, "standard.rules_version"),
        source=_text(data, "standard.source"),
        size_thresholds=_size_thresholds(data),
        growth_mm=_number(data, f"thresholds.growth.{'mm_ge' if inclusive else 'mm_gt'}"),
        growth_inclusive=inclusive,
        growth_mm3=_number(data, "thresholds.growth.mm3_gt") if volume else None,
        growth_window_days=round(
            _number(data, "thresholds.growth.interval_months") * _DAYS_PER_MONTH
        ),
        category_order=_category_order(data),
        step_down=STEP_DOWN,
        four_x_eligible=_four_x_eligible(data),
        s_coronary_calcification=S_CORONARY_CALCIFICATION,
        aorta_dilated_mm=aorta[0],
        aorta_aneurysm_mm=aorta[1],
        pulmonary_artery_dilated_mm=artery[0],
        uspstf_age=(
            int(_number(data, "eligibility.age.min")),
            int(_number(data, "eligibility.age.max")),
        ),
        uspstf_pack_years=_number(data, "eligibility.pack_years_min"),
        uspstf_smoking_status=tuple(
            SmokingStatus(s) for s in _texts(data, "eligibility.smoking_status")
        ),
        uspstf_years_since_quit=_number(data, "eligibility.years_since_quit_max"),
        follow_up_months=FOLLOW_UP_MONTHS,
        zero_recommendations=ZERO_RECOMMENDATIONS,
        recommendations=RECOMMENDATIONS,
    )


# The rule set of each version, equal to rules_from_ontology(ontology.yaml) (a unit test checks).
LUNGRADS_2022 = LungRadsRules(
    rules_version="ACR-LungRADS-v2022",
    source="ACR Lung-RADS v2022 Assessment Categories (release date November 2022)",
    size_thresholds={
        D4: SizeThreshold(mm=4, mm3=34),
        D6: SizeThreshold(mm=6, mm3=113),
        D8: SizeThreshold(mm=8, mm3=268),
        D10_JUXTAPLEURAL: SizeThreshold(mm=10, mm3=524),
        D15: SizeThreshold(mm=15, mm3=1767),
        D30: SizeThreshold(mm=30, mm3=14137),
        PET_CT_SOLID: SizeThreshold(mm=8, mm3=268),
    },
    growth_mm=1.5,
    growth_mm3=2,  # ACR note 6: "> 1.5 mm (> 2 mm3)"
    growth_window_days=366,  # 12 months, leap year included
    category_order=(
        Category.C1,
        Category.C2,
        Category.C3,
        Category.C4A,
        Category.C4B,
        Category.C4X,
    ),
    step_down=STEP_DOWN,
    four_x_eligible=(Category.C3, Category.C4A, Category.C4B),
    s_coronary_calcification=S_CORONARY_CALCIFICATION,
    # department normal template (ontology `measurements`)
    aorta_dilated_mm=42,
    aorta_aneurysm_mm=50,
    pulmonary_artery_dilated_mm=31,
    uspstf_age=(50, 80),
    uspstf_pack_years=20,
    uspstf_smoking_status=(SmokingStatus.CURRENT, SmokingStatus.HEAVY, SmokingStatus.FORMER),
    uspstf_years_since_quit=15,
    follow_up_months=FOLLOW_UP_MONTHS,
    zero_recommendations=ZERO_RECOMMENDATIONS,
    recommendations=RECOMMENDATIONS,
)

LUNGRADS_2026 = LUNGRADS_2022.model_copy(
    update={
        "rules_version": "ACR-LungRADS-v2026",
        "source": "ACR Lung-RADS v2026 Assessment Categories (release date November 2026)",
        "size_thresholds": {
            key: SizeThreshold(mm=threshold.mm)
            for key, threshold in LUNGRADS_2022.size_thresholds.items()
        },
        "growth_mm": 2.0,  # ACR v2026 note 3: 2 mm or more
        "growth_inclusive": True,
        "growth_mm3": None,
    }
)
