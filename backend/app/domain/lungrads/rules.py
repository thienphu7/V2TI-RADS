"""ACR Lung-RADS v2022 thresholds as data.

Source: ACR Lung-RADS v2022 (released 11/2022), category table and notes, as transcribed in
the physician-review spec (DAC-TA-LUNG-RADS, sections 4 and 8). Every size boundary has a mean
diameter (mm) and a volume (mm3) value; volume is used only when no diameter was read (R4).
"""

from pydantic import BaseModel, ConfigDict

from app.domain.lungrads.models import (
    Category,
    CoronaryCalcification,
    RecommendationKey,
    ZeroReason,
)

# keys of LungRadsRules.size_thresholds
SMALL = "small"  # 4 mm: new solid 2|3 (L-S5/S6); new or growing solid component 4A|4B (L-P6/P7)
BASELINE = "baseline"  # 6 mm: baseline solid 2|3, new solid 3|4A, part-solid size rows
SUSPICIOUS = "suspicious"  # 8 mm: solid 3|4A, new or growing solid 4A|4B, solid component 4A|4B
JUXTAPLEURAL = "juxtapleural"  # 10 mm: upper limit of a category 2 juxtapleural nodule (L-J1)
LARGE = "large"  # 15 mm: baseline solid 4A|4B
GGN_LARGE = "ggn_large"  # 30 mm: non-solid 2|3


class SizeThreshold(BaseModel):
    """One size boundary: a mean diameter and the equivalent volume."""

    model_config = ConfigDict(frozen=True)

    mm: float
    mm3: int


class LungRadsRules(BaseModel):
    """Lung-RADS rule set used by the category engine."""

    model_config = ConfigDict(frozen=True)

    rules_version: str
    source: str
    size_thresholds: dict[str, SizeThreshold]
    growth_mm: float  # growth = mean diameter increase above this ...
    growth_mm3: float  # ... or volume increase above this when only volumes were read ...
    growth_window_days: int  # ... within 12 months (note 6)
    category_order: tuple[Category, ...]  # lowest to highest, for R1 and R0
    step_down: dict[Category, Category]  # one step below the size category (L-F5)
    four_x_eligible: tuple[Category, ...]  # categories a 4X suggestion may upgrade
    s_ascending_aorta_mm: float
    s_pulmonary_artery_mm: float
    s_coronary_calcification: tuple[CoronaryCalcification, ...]
    aorta_aneurysm_mm: float  # ascending aorta: >= s_ascending_aorta_mm dilated, >= this aneurysm
    uspstf_age: tuple[int, int]  # USPSTF 2021: age range, inclusive ...
    uspstf_pack_years: float  # ... at least this many pack-years ...
    uspstf_years_since_quit: float  # ... and smoking now or quit at most this many years ago
    follow_up_months: dict[RecommendationKey, tuple[int, int]]  # LDCT interval from this exam
    zero_recommendations: dict[ZeroReason, RecommendationKey]
    recommendations: dict[Category, RecommendationKey]

    def threshold(self, key: str) -> SizeThreshold:
        """Size boundary by key (SMALL, BASELINE, ...)."""
        return self.size_thresholds[key]

    def rank(self, category: Category) -> int:
        """Order of a nodule category (1 < 2 < 3 < 4A < 4B < 4X)."""
        return self.category_order.index(category)


LUNGRADS_2022 = LungRadsRules(
    rules_version="ACR-LungRADS-2022",
    source="ACR Lung-RADS v2022 (11/2022)",
    size_thresholds={
        SMALL: SizeThreshold(mm=4, mm3=34),
        BASELINE: SizeThreshold(mm=6, mm3=113),
        SUSPICIOUS: SizeThreshold(mm=8, mm3=268),
        JUXTAPLEURAL: SizeThreshold(mm=10, mm3=524),
        LARGE: SizeThreshold(mm=15, mm3=1767),
        GGN_LARGE: SizeThreshold(mm=30, mm3=14137),
    },
    growth_mm=1.5,
    growth_mm3=2,  # ACR note 6: "> 1.5 mm (> 2 mm3)"; spec D5
    growth_window_days=366,  # 12 months, leap year included
    category_order=(
        Category.C1,
        Category.C2,
        Category.C3,
        Category.C4A,
        Category.C4B,
        Category.C4X,
    ),
    # physician to confirm (spec §4.2 L-F5, revised in §8): stable nodule, prior category unknown
    step_down={
        Category.C2: Category.C2,
        Category.C3: Category.C2,
        Category.C4A: Category.C3,
        Category.C4B: Category.C4B,
    },
    # physician to confirm (spec §4.3): 4X suggested on category 3 or 4 nodules only
    four_x_eligible=(Category.C3, Category.C4A, Category.C4B),
    # physician to confirm (spec §4.3): S suggestion triggers, not yet checked against the ACR
    # incidental findings papers
    s_ascending_aorta_mm=42,
    s_pulmonary_artery_mm=31,
    s_coronary_calcification=(CoronaryCalcification.MODERATE, CoronaryCalcification.SEVERE),
    # hospital template (spec §2 vessels): >= 42 mm dilated, >= 50 mm aneurysm
    aorta_aneurysm_mm=50,
    uspstf_age=(50, 80),
    uspstf_pack_years=20,
    uspstf_years_since_quit=15,
    follow_up_months={
        RecommendationKey.LDCT_1_3_MONTHS: (1, 3),
        RecommendationKey.LDCT_3_MONTHS: (3, 3),
        RecommendationKey.LDCT_6_MONTHS: (6, 6),
        RecommendationKey.LDCT_12_MONTHS: (12, 12),
    },
    zero_recommendations={
        ZeroReason.COMPARISON_PENDING: RecommendationKey.COMPARE_PRIOR,
        ZeroReason.NOT_FULLY_EVALUABLE: RecommendationKey.ADDITIONAL_IMAGING,
        ZeroReason.INFECTIOUS_SUSPECTED: RecommendationKey.LDCT_1_3_MONTHS,
    },
    recommendations={
        Category.C1: RecommendationKey.LDCT_12_MONTHS,
        Category.C2: RecommendationKey.LDCT_12_MONTHS,
        Category.C3: RecommendationKey.LDCT_6_MONTHS,
        Category.C4A: RecommendationKey.LDCT_3_MONTHS,
        Category.C4B: RecommendationKey.DIAGNOSTIC_WORKUP,
        Category.C4X: RecommendationKey.DIAGNOSTIC_WORKUP,
    },
)
