"""Inputs and results of the Lung-RADS v2022 engine.

Identifiers and values follow the ACR Lung-RADS v2022 lexicon; physician-facing text is not
produced here (notices and recommendations are stable keys).
"""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Category(StrEnum):
    """Lung-RADS category. 4X is a category of its own, never a suffix ("4BX" is wrong)."""

    C0 = "0"
    C1 = "1"
    C2 = "2"
    C3 = "3"
    C4A = "4A"
    C4B = "4B"
    C4X = "4X"


class NoduleType(StrEnum):
    """Kind of finding; the first three are the attenuation of an ordinary nodule."""

    SOLID = "solid"
    PART_SOLID = "part_solid"
    NON_SOLID = "non_solid"  # ground-glass nodule (GGN)
    AIRWAY = "airway"
    ATYPICAL_CYST = "atypical_cyst"
    BENIGN_CALCIFIED = "benign_calcified"
    FAT = "fat"


class Evolution(StrEnum):
    """Change of the nodule against the comparison exam."""

    BASELINE = "baseline"
    NEW = "new"
    GROWING = "growing"
    STABLE = "stable"
    DECREASED = "decreased"
    SLOW_GROWING = "slow_growing"  # over several exams, never > 1.5 mm in 12 months (note 8)
    NEW_SOLID_COMPONENT = "new_solid_component"  # new or growing solid component (part-solid)


class Calcification(StrEnum):
    """Calcification pattern; the benign patterns make the nodule category 1."""

    NONE = "none"
    BENIGN_COMPLETE = "benign_complete"
    BENIGN_CENTRAL = "benign_central"
    BENIGN_POPCORN = "benign_popcorn"
    BENIGN_CONCENTRIC = "benign_concentric"
    NONSPECIFIC_PUNCTATE = "nonspecific_punctate"
    NONSPECIFIC_ECCENTRIC = "nonspecific_eccentric"
    NONSPECIFIC_AMORPHOUS = "nonspecific_amorphous"


BENIGN_CALCIFICATIONS = frozenset(
    {
        Calcification.BENIGN_COMPLETE,
        Calcification.BENIGN_CENTRAL,
        Calcification.BENIGN_POPCORN,
        Calcification.BENIGN_CONCENTRIC,
    }
)


class Margin(StrEnum):
    """Nodule margin; spiculation contributes to a 4X suggestion."""

    SMOOTH = "smooth"
    IRREGULAR = "irregular"
    ILL_DEFINED = "ill_defined"
    SPICULATED = "spiculated"


class Shape2D(StrEnum):
    """2D shape; oval, lentiform and triangular qualify a juxtapleural nodule (L-J1)."""

    ROUND = "round"
    OVAL = "oval"
    TRIANGULAR = "triangular"
    LOBULATED = "lobulated"
    LENTIFORM = "lentiform"


class AirwayLevel(StrEnum):
    """Level of an airway nodule."""

    SEGMENTAL_OR_PROXIMAL = "segmental_or_proximal"
    SUBSEGMENTAL = "subsegmental"


class CystWall(StrEnum):
    """Wall of an atypical cyst: thin < 2 mm, thick >= 2 mm."""

    THIN = "thin"
    THICK = "thick"


class CystChange(StrEnum):
    """Change of an atypical cyst at follow-up."""

    CYSTIC_COMPONENT_GROWING = "cystic_component_growing"
    WALL_GROWING = "wall_growing"  # wall thickening or growing mural nodule
    BECAME_MULTILOCULAR = "became_multilocular"
    MORE_LOCULATION_OR_OPACITY = "more_loculation_or_opacity"


class ExtraSuspicion(StrEnum):
    """Additional features that may make a category 3 or 4 nodule 4X (note 14)."""

    SPICULATION = "spiculation"
    LYMPHADENOPATHY = "lymphadenopathy"
    METASTATIC_DISEASE = "metastatic_disease"
    GGN_DOUBLED_IN_ONE_YEAR = "ggn_doubled_in_one_year"
    OTHER = "other"


class FollowUpType(StrEnum):
    """Which exam of the screening pathway this one is."""

    BASELINE = "baseline"
    ANNUAL = "annual"
    FU_6M = "fu_6m"
    FU_3M = "fu_3m"
    FU_1_3M = "fu_1_3m"


class ExamPurpose(StrEnum):
    """Screening, or follow-up of a known lung cancer (not categorized, note 16)."""

    SCREENING = "screening"
    KNOWN_CANCER = "known_cancer"


class CoronaryCalcification(StrEnum):
    """Coronary artery calcification grade."""

    NONE = "none"
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"


class SmokingStatus(StrEnum):
    """Smoking history; "heavy" is the hospital template's own value (spec §2, to confirm)."""

    NEVER = "never"
    FORMER = "former"
    CURRENT = "current"
    HEAVY = "heavy"


class NoduleCount(StrEnum):
    """How many nodules the lungs have; at most five are described in detail."""

    NONE = "none"
    SINGLE = "single"
    LT10 = "lt10"
    GT10 = "gt10"


class VesselSize(StrEnum):
    """Size class of the ascending aorta or the pulmonary trunk."""

    NORMAL = "normal"
    DILATED = "dilated"
    ANEURYSM = "aneurysm"  # ascending aorta only


class GrowthUnit(StrEnum):
    """What a growth check compared: mean diameters, or volumes when only volumes were read."""

    MM = "mm"
    MM3 = "mm3"


class AssessmentStatus(StrEnum):
    """How far the nodule could be categorized."""

    COMPLETE = "complete"
    PROVISIONAL = "provisional"  # a lower bound: a missing measurement could raise it
    INSUFFICIENT = "insufficient"  # no category without the missing data
    NOT_CATEGORIZED = "not_categorized"  # e.g. thin-walled unilocular cyst (L-C0)


class Notice(StrEnum):
    """Stable codes of the remarks the engine makes for the physician."""

    MEAN_FROM_SINGLE_AXIS = "MEAN_FROM_SINGLE_AXIS"
    GROWTH_BELOW_THRESHOLD = "GROWTH_BELOW_THRESHOLD"
    GROWTH_NOT_DICTATED = "GROWTH_NOT_DICTATED"
    GROWTH_INTERVAL_OVER_12_MONTHS = "GROWTH_INTERVAL_OVER_12_MONTHS"
    GROWTH_INTERVAL_UNKNOWN = "GROWTH_INTERVAL_UNKNOWN"
    PRIOR_CATEGORY_UNKNOWN = "PRIOR_CATEGORY_UNKNOWN"
    CONSIDER_4X_GGN_GROWTH = "CONSIDER_4X_GGN_GROWTH"
    SOLID_COMPONENT_NOT_MEASURED = "SOLID_COMPONENT_NOT_MEASURED"
    EVOLUTION_NOT_APPLICABLE = "EVOLUTION_NOT_APPLICABLE"
    CATEGORY_MISMATCH = "CATEGORY_MISMATCH"  # the dictated category differs (R7)
    NODULE_COUNT_MISMATCH = "NODULE_COUNT_MISMATCH"  # dictated count below the described nodules


class ZeroReason(StrEnum):
    """Why the exam is category 0 (R2)."""

    COMPARISON_PENDING = "comparison_pending"
    NOT_FULLY_EVALUABLE = "not_fully_evaluable"
    INFECTIOUS_SUSPECTED = "infectious_suspected"


class RecommendationKey(StrEnum):
    """Management recommendation; the printed sentence lives with the physician-facing text."""

    COMPARE_PRIOR = "compare_prior"
    ADDITIONAL_IMAGING = "additional_imaging"
    LDCT_1_3_MONTHS = "ldct_1_3_months"
    LDCT_12_MONTHS = "ldct_12_months"
    LDCT_6_MONTHS = "ldct_6_months"
    LDCT_3_MONTHS = "ldct_3_months"
    AIRWAY_REFERRAL = "airway_referral"
    DIAGNOSTIC_WORKUP = "diagnostic_workup"
    NOT_APPLICABLE = "not_applicable"


class NoduleInput(BaseModel):
    """One nodule as dictated; None = not described."""

    model_config = ConfigDict(frozen=True)

    id: str | None = None
    type: NoduleType
    long_mm: float | None = Field(default=None, gt=0)
    short_mm: float | None = Field(default=None, gt=0)
    mean_mm: float | None = Field(default=None, gt=0)  # used when the axes are not given
    solid_long_mm: float | None = Field(default=None, gt=0)
    solid_short_mm: float | None = Field(default=None, gt=0)
    solid_mean_mm: float | None = Field(default=None, gt=0)
    volume_mm3: float | None = Field(default=None, gt=0)
    solid_volume_mm3: float | None = Field(default=None, gt=0)
    shape_2d: Shape2D | None = None
    margin: Margin | None = None
    juxtapleural: bool = False
    fat: bool = False
    calcification: Calcification | None = None
    evolution: Evolution | None = None
    prior_long_mm: float | None = Field(default=None, gt=0)
    prior_short_mm: float | None = Field(default=None, gt=0)
    prior_mean_mm: float | None = Field(default=None, gt=0)
    prior_solid_mean_mm: float | None = Field(default=None, gt=0)
    prior_volume_mm3: float | None = Field(default=None, gt=0)
    prior_solid_volume_mm3: float | None = Field(default=None, gt=0)
    prior_date: date | None = None
    prior_category: Category | None = None  # falls back to the exam's prior category
    follow_up_type: FollowUpType | None = None  # falls back to the exam's follow-up type
    proven_benign: bool = False  # benign after diagnostic workup (L-F3)
    airway_level: AirwayLevel | None = None
    airway_air_no_soft_tissue: bool = False  # air, no soft tissue: likely secretions (L-A4)
    cyst_wall: CystWall | None = None
    cyst_multilocular: bool = False
    cyst_change: tuple[CystChange, ...] = ()
    cavitary: bool = False  # cavitating nodule, mainly thick wall: solid rules (L-C8)
    extra_suspicion: tuple[ExtraSuspicion, ...] = ()
    stated_category: Category | None = None  # a category heard in dictation (R7)


class ExamInput(BaseModel):
    """One low-dose CT screening exam."""

    model_config = ConfigDict(frozen=True)

    purpose: ExamPurpose = ExamPurpose.SCREENING
    age: int | None = Field(default=None, ge=0)
    smoking_status: SmokingStatus | None = None
    pack_years: float | None = Field(default=None, ge=0)
    years_since_quit: float | None = Field(default=None, ge=0)
    exam_date: date | None = None
    comparison_pending: bool = False
    fully_evaluable: bool = True
    infectious_suspected: bool = False
    prior_category: Category | None = None
    follow_up_type: FollowUpType | None = None
    nodules: tuple[NoduleInput, ...] = ()
    nodule_count: NoduleCount | None = None  # dictated; when absent, counted from `nodules`
    lymphadenopathy: bool = False  # mediastinal / hilar
    s_findings: bool = False  # significant non-lung-cancer finding dictated by the physician
    ascending_aorta_mm: float | None = Field(default=None, gt=0)
    pulmonary_artery_mm: float | None = Field(default=None, gt=0)
    coronary_calcification: CoronaryCalcification | None = None
    bones_suspicious: bool = False
    extrapulmonary_mass: bool = False  # a mass in another organ
    stated_category: Category | None = None  # an exam category heard in dictation (R7)


class GrowthCheck(BaseModel):
    """Measured change against the prior exam (R5, ACR note 6)."""

    model_config = ConfigDict(frozen=True)

    unit: GrowthUnit  # mean diameters (mm), or volumes (mm3) when only volumes were read (R4)
    prior: float
    current: float
    delta: float
    interval_days: int | None
    exceeds_threshold: bool  # grew by more than the growth threshold of the unit
    within_window: bool | None  # interval <= 12 months; None = dates unknown
    is_growth: bool | None  # ACR growth; None = cannot tell without the interval


class NoduleAssessment(BaseModel):
    """Category of one nodule with the rules that fired."""

    model_config = ConfigDict(frozen=True)

    nodule_id: str | None
    position: int  # 1-based order in the exam; a display number, not an identity
    category: Category | None
    status: AssessmentStatus
    rules: list[str] = Field(default_factory=list)
    mean_mm: float | None = None
    solid_mean_mm: float | None = None
    evolution: Evolution | None = None  # the evolution the category was computed with
    growth: GrowthCheck | None = None
    missing: list[str] = Field(default_factory=list)
    notices: list[Notice] = Field(default_factory=list)
    suggest_4x: bool = False
    category_mismatch: bool = False  # the dictated category differs from the computed one (R7)


class FollowUpWindow(BaseModel):
    """When the next low-dose CT is due, counted from this exam (spec §4.4, ACR note 2)."""

    model_config = ConfigDict(frozen=True)

    months_min: int
    months_max: int
    earliest: date | None  # None without an exam date
    latest: date | None


class ExamAssessment(BaseModel):
    """Exam category, recommendation and suggestions (4X and S are never auto-assigned)."""

    model_config = ConfigDict(frozen=True)

    rules_version: str
    applicable: bool  # False for a known lung cancer (R3)
    category: Category | None
    nodule_category: Category | None  # R1 maximum over the nodules, before R2
    rules: list[str] = Field(default_factory=list)
    zero_reasons: list[ZeroReason] = Field(default_factory=list)
    recommendation: RecommendationKey
    nodules: list[NoduleAssessment] = Field(default_factory=list)
    complete: bool = True
    suggest_4x: bool = False
    suggest_s: bool = False
    s_reasons: list[str] = Field(default_factory=list)
    notices: list[Notice] = Field(default_factory=list)
    category_mismatch: bool = False  # the dictated exam category differs (R7)
    consider_pet_ct: bool = False  # 4A-4X with a solid nodule or solid component >= 8 mm
    follow_up: FollowUpWindow | None = None  # only when the recommendation is a scheduled LDCT
    nodule_count: NoduleCount = NoduleCount.NONE
    uspstf_eligible: bool | None = None  # None = not enough data; never blocks signing
    uspstf_missing: list[str] = Field(default_factory=list)
    ascending_aorta: VesselSize | None = None
    pulmonary_artery: VesselSize | None = None
