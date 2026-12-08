"""ACR Lung-RADS v2022 thresholds as data.

Source: ACR Lung-RADS v2022 (released 11/2022), category table and notes. Threshold keys are
the names of the pack ontology's `thresholds` block. Every size boundary has a mean diameter
(mm) and a volume (mm3) value; volume is used only when no diameter was read (ACR note 4).
"""

from pydantic import BaseModel, ConfigDict

from app.domain.lungrads.models import (
    Category,
    CoronaryCalcification,
    RecommendationKey,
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


class SizeThreshold(BaseModel):
    """One size boundary: a mean diameter and the equivalent volume."""

    model_config = ConfigDict(frozen=True)

    mm: float
    mm3: float


class LungRadsRules(BaseModel):
    """Lung-RADS rule set used by the category engine."""

    model_config = ConfigDict(frozen=True)

    rules_version: str
    source: str
    size_thresholds: dict[str, SizeThreshold]
    growth_mm: float  # growth = mean diameter increase above this ...
    growth_mm3: float  # ... or volume increase above this when only volumes were read ...
    growth_window_days: int  # ... within 12 months (note 6)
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


LUNGRADS_2022 = LungRadsRules(
    rules_version="ACR-LungRADS-2022",
    source="ACR Lung-RADS v2022 (11/2022)",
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
    # P1, physician to confirm: stable nodule whose prior category is not 3 / 4A
    step_down={
        Category.C2: Category.C2,
        Category.C3: Category.C2,
        Category.C4A: Category.C3,
        Category.C4B: Category.C4B,
    },
    four_x_eligible=(Category.C3, Category.C4A, Category.C4B),
    # physician to confirm (proposal P6): S suggestion triggers, not yet checked against the ACR
    # incidental findings papers
    s_coronary_calcification=(CoronaryCalcification.MODERATE, CoronaryCalcification.SEVERE),
    # department normal template (ontology `measurements`)
    aorta_dilated_mm=42,
    aorta_aneurysm_mm=50,
    pulmonary_artery_dilated_mm=31,
    uspstf_age=(50, 80),
    uspstf_pack_years=20,
    uspstf_smoking_status=(SmokingStatus.CURRENT, SmokingStatus.HEAVY, SmokingStatus.FORMER),
    uspstf_years_since_quit=15,
    follow_up_months={
        RecommendationKey.LDCT_1_3M: (1, 3),
        RecommendationKey.LDCT_3M: (3, 3),
        RecommendationKey.LDCT_6M: (6, 6),
        RecommendationKey.ANNUAL_LDCT: (12, 12),
    },
    zero_recommendations={
        ZeroReason.COMPARISON_PENDING: RecommendationKey.COMPARISON_PRIOR,
        ZeroReason.NOT_FULLY_EVALUABLE: RecommendationKey.ADDITIONAL_IMAGING,
        ZeroReason.INFECTION: RecommendationKey.LDCT_1_3M,
    },
    recommendations={
        Category.C1: RecommendationKey.ANNUAL_LDCT,
        Category.C2: RecommendationKey.ANNUAL_LDCT,
        Category.C3: RecommendationKey.LDCT_6M,
        Category.C4A: RecommendationKey.LDCT_3M,
        Category.C4B: RecommendationKey.DIAGNOSTIC_WORKUP,
        Category.C4X: RecommendationKey.DIAGNOSTIC_WORKUP,
    },
)
