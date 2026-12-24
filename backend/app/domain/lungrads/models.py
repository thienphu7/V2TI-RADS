"""Inputs and results of the Lung-RADS engine, shared by v2022 and v2026 (ADR 0015).

Field names, value names and rule ids follow the Lung-RADS pack ontologies
(`data/forms/lungrads-*/ontology.yaml`, ADR 0012 §3-4). A field only one version has is None or
False in the other. Note numbers are those of v2022 unless a comment says v2026. The
ontology prefixes every field with its group; here the group is dropped on its own model
(`nodule.margin` is `NoduleInput.margin`, `exam.pack_years` is `ExamInput.pack_years`) and
kept as a prefix otherwise (`airway.contains_air` is `NoduleInput.airway_contains_air`,
`lungs.fully_evaluable` is `ExamInput.lungs_fully_evaluable`). Fields marked "engine only" have
no ontology field yet.
Physician-facing text is not produced here (notices and recommendations are stable keys).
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


class RuleId(StrEnum):
    """Every rule id the engine can fire.

    The ontology's `assessment` rows (exam rules, lesion rules, the 4X upgrade) and inference
    I02, plus P1-P14: engine rules the ACR table has no row for, awaiting physician review
    (`assessment.awaiting_review` of the ontology). An id means the same row in both versions; a
    row that moved to another category in v2026 has an id of its own.
    """

    E0_PRIOR = "E0-PRIOR"
    E0_NOT_EVALUABLE = "E0-NOT-EVALUABLE"
    E0_INFECTION = "E0-INFECTION"
    E1_NO_NODULES = "E1-NO-NODULES"
    N1_CALC = "N1-CALC"
    N1_FAT = "N1-FAT"
    N2_JUXTAPLEURAL = "N2-JUXTAPLEURAL"
    N2_SOLID_BASELINE = "N2-SOLID-BASELINE"
    N2_SOLID_NEW = "N2-SOLID-NEW"
    N2_PART_SOLID_BASELINE = "N2-PART-SOLID-BASELINE"
    N2_GGN_SMALL = "N2-GGN-SMALL"
    N2_GGN_LARGE_STABLE = "N2-GGN-LARGE-STABLE"
    N2_STEP_FROM_3 = "N2-STEP-FROM-3"
    N2_PROVEN_BENIGN = "N2-PROVEN-BENIGN"
    A2_SUBSEGMENTAL = "A2-SUBSEGMENTAL"
    A2_AIR_CONTENT = "A2-AIR-CONTENT"
    N3_SOLID_BASELINE = "N3-SOLID-BASELINE"
    N3_SOLID_NEW = "N3-SOLID-NEW"
    N3_PART_SOLID_BASELINE = "N3-PART-SOLID-BASELINE"
    N3_PART_SOLID_NEW = "N3-PART-SOLID-NEW"
    N3_GGN_LARGE = "N3-GGN-LARGE"
    C3_GROWING_CYSTIC = "C3-GROWING-CYSTIC"
    N3_STEP_FROM_4A = "N3-STEP-FROM-4A"
    N4A_SOLID_BASELINE = "N4A-SOLID-BASELINE"
    N4A_SOLID_GROWING = "N4A-SOLID-GROWING"
    N4A_SOLID_NEW = "N4A-SOLID-NEW"
    N4A_PART_SOLID_BASELINE = "N4A-PART-SOLID-BASELINE"
    N4A_PART_SOLID_NEW_COMPONENT = "N4A-PART-SOLID-NEW-COMPONENT"
    A4A_SEGMENTAL = "A4A-SEGMENTAL"
    C4A_THICK_WALLED = "C4A-THICK-WALLED"
    C4A_MULTILOCULAR = "C4A-MULTILOCULAR"
    C4A_BECAME_MULTILOCULAR = "C4A-BECAME-MULTILOCULAR"
    N4B_SOLID_BASELINE = "N4B-SOLID-BASELINE"
    N4B_SOLID_NEW_GROWING = "N4B-SOLID-NEW-GROWING"
    N4B_PART_SOLID_BASELINE = "N4B-PART-SOLID-BASELINE"
    N4B_PART_SOLID_NEW_COMPONENT = "N4B-PART-SOLID-NEW-COMPONENT"
    N4B_SLOW_GROWING = "N4B-SLOW-GROWING"
    A4B_PERSISTENT = "A4B-PERSISTENT"
    C4B_GROWING_WALL = "C4B-GROWING-WALL"
    C4B_GROWING_MULTILOCULAR = "C4B-GROWING-MULTILOCULAR"
    X_4X = "X-4X"
    # ontology inference: a cavitary nodule without an attenuation is managed as solid (note 12d)
    I02 = "I02"
    # awaiting physician review: proposals P1-P7 of doi-chieu-ontology-pr90.md §3
    P1 = "P1"  # stable or smaller nodule, prior category not 3 / 4A: one step down
    P2 = "P2"  # ground-glass nodule >= 30 mm growing: 3
    P3 = "P3"  # subsegmental airway nodule growing: as a solid nodule
    P4 = "P4"  # thick-walled or multilocular cyst stable at follow-up: 3
    P5 = "P5"  # thin-walled cyst: not categorized
    P6 = "P6"  # which findings suggest S
    P7 = "P7"  # category 0 wins over the category of a lesion
    # rows only v2026 has
    E0_CONSOLIDATION = "E0-CONSOLIDATION"
    N1_JUXTAPLEURAL = "N1-JUXTAPLEURAL"
    N1_GGN_SMALL = "N1-GGN-SMALL"
    N1_RESOLVED = "N1-RESOLVED"
    N1_PROVEN_BENIGN = "N1-PROVEN-BENIGN"
    N2_SOLID_SLOW = "N2-SOLID-SLOW"
    N2_NEW_AFTER_0 = "N2-NEW-AFTER-0"
    N2_GGN_MEDIUM = "N2-GGN-MEDIUM"
    C3_MULTILOCULAR = "C3-MULTILOCULAR"
    C3_BECAME_MULTILOCULAR = "C3-BECAME-MULTILOCULAR"
    C4A_MULTILOCULAR_GROUND_GLASS = "C4A-MULTILOCULAR-GROUND-GLASS"
    C4A_GROWING_MULTILOCULAR = "C4A-GROWING-MULTILOCULAR"
    N4A_STEP_FROM_4B = "N4A-STEP-FROM-4B"
    N4B_SOLID_SLOW = "N4B-SOLID-SLOW"
    N4B_PART_SOLID_SLOW = "N4B-PART-SOLID-SLOW"
    N4B_GGN_GROWING = "N4B-GGN-GROWING"
    A4B_SUBSEGMENTAL_GROWING = "A4B-SUBSEGMENTAL-GROWING"
    C4B_MULTILOCULAR_SOLID = "C4B-MULTILOCULAR-SOLID"
    # findings v2026 leaves without a category
    U_CYST_THIN_WALLED = "U-CYST-THIN-WALLED"
    U_AIRWAY_AIR = "U-AIRWAY-AIR"
    # proposals for the gaps of v2026, awaiting physician review (its pack's `awaiting_review`)
    P8 = "P8"  # the two ways to round a half millimetre give two categories: the higher
    P9 = "P9"  # ground-glass nodule < 6 mm at follow-up: 1, or 2 when it grows
    P10 = "P10"  # slow-growing solid component < 4 mm: 4A
    P11 = "P11"  # ground-glass nodule >= 30 mm getting smaller: 2
    P12 = "P12"  # juxtapleural nodule stable, smaller or slow-growing: 1
    P13 = "P13"  # cyst with more loculation or opacity: 4A
    P14 = "P14"  # slow-growing subsegmental airway nodule: 4B


class Lesion(StrEnum):
    """Kind of lesion an assessment row reads (`assessment.rules[].lesion`)."""

    NODULE = "nodule"
    AIRWAY = "airway"
    CYST = "cyst"


class Attenuation(StrEnum):
    """`nodule.attenuation`."""

    SOLID = "solid"
    PART_SOLID = "part_solid"
    GROUND_GLASS = "ground_glass"


class Evolution(StrEnum):
    """`nodule.evolution`; also the values of `airway.evolution` and the solid component's."""

    BASELINE = "baseline"
    STABLE = "stable"
    NEW = "new"
    GROWING = "growing"
    SLOW_GROWING = "slow_growing"  # over several exams, never > 1.5 mm in 12 months (note 8)
    DECREASING = "decreasing"


class Calcification(StrEnum):
    """`nodule.calcification`: whether there is calcification and its group."""

    NONE = "none"
    BENIGN = "benign"
    NONSPECIFIC = "nonspecific"


class CalcificationPattern(StrEnum):
    """`nodule.calcification_pattern`; the first four are the ACR benign patterns."""

    DIFFUSE = "diffuse"  # ACR complete
    CENTRAL = "central"
    LAMINAR = "laminar"  # ACR concentric ring
    POPCORN = "popcorn"
    PUNCTATE = "punctate"
    ECCENTRIC = "eccentric"
    AMORPHOUS = "amorphous"


BENIGN_CALCIFICATION_PATTERNS = frozenset(
    {
        CalcificationPattern.DIFFUSE,
        CalcificationPattern.CENTRAL,
        CalcificationPattern.LAMINAR,
        CalcificationPattern.POPCORN,
    }
)


class Fat(StrEnum):
    """`nodule.fat`."""

    ABSENT = "absent"
    PRESENT = "present"


class Margin(StrEnum):
    """`nodule.margin`; spiculation contributes to a 4X suggestion."""

    SMOOTH = "smooth"
    IRREGULAR = "irregular"
    SPICULATED = "spiculated"
    ILL_DEFINED = "ill_defined"


class Shape2D(StrEnum):
    """`nodule.shape_2d`; oval, lentiform and triangular qualify a juxtapleural nodule."""

    ROUND = "round"
    OVAL = "oval"
    LENTIFORM = "lentiform"
    TRIANGULAR = "triangular"
    LOBULAR = "lobular"


class Juxtapleural(StrEnum):
    """`nodule.juxtapleural`: which pleura the nodule abuts, if any."""

    NONE = "none"
    PERIFISSURAL = "perifissural"
    COSTAL_PLEURA = "costal_pleura"
    MEDIASTINAL_PLEURA = "mediastinal_pleura"


class SuspiciousFeature(StrEnum):
    """`nodule.suspicious_features`: may make a category 3 or 4 nodule 4X (note 14)."""

    LYMPHADENOPATHY = "lymphadenopathy"
    METASTATIC_DISEASE = "metastatic_disease"
    GGN_DOUBLING = "ggn_doubling"
    PLEURAL_INVASION = "pleural_invasion"
    OTHER = "other"


class AirwayNodule(StrEnum):
    """`airway.nodule`: level of an airway nodule."""

    NONE = "none"
    SUBSEGMENTAL = "subsegmental"
    SEGMENTAL_OR_PROXIMAL = "segmental_or_proximal"


class CystType(StrEnum):
    """`cyst.type`: thin-walled < 2 mm unilocular, thick-walled >= 2 mm, multilocular."""

    THIN_WALLED = "thin_walled"
    THICK_WALLED = "thick_walled"
    MULTILOCULAR = "multilocular"


class CystChange(StrEnum):
    """`cyst.change`: the cyst at this exam against the comparison exam."""

    BASELINE = "baseline"
    STABLE = "stable"
    GROWING_CYSTIC_COMPONENT = "growing_cystic_component"
    GROWING_WALL = "growing_wall"  # wall thickening or growing mural nodule
    BECAME_MULTILOCULAR = "became_multilocular"
    GROWING_MULTILOCULAR = "growing_multilocular"
    INCREASED_LOCULATION_OR_OPACITY = "increased_loculation_or_opacity"


class CystComponent(StrEnum):
    """`cyst.component` (v2026): the solid or ground-glass part of a multilocular cyst."""

    NONE = "none"
    GROUND_GLASS = "ground_glass"
    SOLID = "solid"


class Consolidation(StrEnum):
    """`lungs.consolidation` (v2026)."""

    NONE = "none"
    SEGMENTAL_OR_LOBAR = "segmental_or_lobar"


class FollowUpType(StrEnum):
    """Which exam of the screening pathway this one is (engine only)."""

    BASELINE = "baseline"
    ANNUAL = "annual"
    FU_6M = "fu_6m"
    FU_3M = "fu_3m"
    FU_1_3M = "fu_1_3m"
    FU_3M_INSTEAD_OF_WORKUP = "fu_3m_instead_of_workup"  # v2026, explicitly selected


class Comparison(StrEnum):
    """`exam.comparison`: is there a prior exam to compare with."""

    NONE = "none"
    AVAILABLE = "available"
    PENDING = "pending"  # prior CT being located: category 0 (note 9)


class FullyEvaluable(StrEnum):
    """`lungs.fully_evaluable`."""

    YES = "yes"
    NO = "no"


class OtherLungFinding(StrEnum):
    """`lungs.other_findings`."""

    EMPHYSEMA = "emphysema"
    INFECTION = "infection"
    INTERSTITIAL_LUNG_DISEASE = "interstitial_lung_disease"
    FIBROSIS = "fibrosis"
    OTHER = "other"


class LymphNodes(StrEnum):
    """`lymph.mediastinal_hilar`: abnormal mediastinal or hilar nodes."""

    ABSENT = "absent"
    PRESENT = "present"


class BonesStatus(StrEnum):
    """`bones.status`."""

    NORMAL = "normal"
    DEGENERATIVE = "degenerative"
    SUSPICIOUS = "suspicious"
    OTHER = "other"


class CoronaryCalcification(StrEnum):
    """`coronary.calcification` grade."""

    NONE = "none"
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"


class SmokingStatus(StrEnum):
    """`exam.smoking_status`; "heavy" is the department form's own value."""

    NEVER = "never"
    FORMER = "former"
    CURRENT = "current"
    HEAVY = "heavy"


class NoduleCount(StrEnum):
    """`lungs.nodule_count`; at most five nodules are described in detail."""

    NONE = "none"
    SINGLE = "single"
    MULTIPLE_LT10 = "multiple_lt10"
    MULTIPLE_GT10 = "multiple_gt10"


class VesselSize(StrEnum):
    """Size class of the ascending aorta or the pulmonary trunk (ontology `measurements`)."""

    NORMAL = "normal"
    DILATED = "dilated"
    ANEURYSM = "aneurysm"  # ascending aorta only


class GrowthUnit(StrEnum):
    """What a growth check compared: mean diameters, or volumes when only volumes were read."""

    MM = "mm"
    MM3 = "mm3"


class AssessmentStatus(StrEnum):
    """How far the lesion could be categorized."""

    COMPLETE = "complete"
    PROVISIONAL = "provisional"  # a lower bound: a missing measurement could raise it
    INSUFFICIENT = "insufficient"  # no category without the missing data
    NOT_CATEGORIZED = "not_categorized"  # not in the table (thin-walled cyst), or no airway nodule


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
    EVOLUTION_NOT_APPLICABLE = "EVOLUTION_NOT_APPLICABLE"  # solid component evolution, no part
    CATEGORY_MISMATCH = "CATEGORY_MISMATCH"  # the physician's category differs
    NODULE_COUNT_MISMATCH = "NODULE_COUNT_MISMATCH"  # dictated count and described nodules disagree
    STEP_INTERVAL_UNKNOWN = "STEP_INTERVAL_UNKNOWN"  # stepped down, interval not known
    STEP_OTHER_INTERVAL = "STEP_OTHER_INTERVAL"  # prior 3 / 4A, seen at another interval
    NODULES_NOT_DESCRIBED = "NODULES_NOT_DESCRIBED"  # nodules were said, none is described
    # v2026
    JUXTAPLEURAL_UNCONFIRMED = "JUXTAPLEURAL_UNCONFIRMED"  # contact or tenting not said: by size
    CYST_COMPONENT_SEPARATE = "CYST_COMPONENT_SEPARATE"  # a nodule of its own (note 11)
    ZERO_NOT_REPEATED = "ZERO_NOT_REPEATED"  # no category 0 on consecutive exams (note 12)
    CHRONIC_NODULAR_DISEASE = "CHRONIC_NODULAR_DISEASE"  # category 2 may be given (note 12)


class ZeroReason(StrEnum):
    """Why the exam is (or may be) category 0: the E0-* rows.

    Infection and consolidation only suggest 0 (`suggest_only`); the others set it.
    """

    COMPARISON_PENDING = "comparison_pending"
    NOT_FULLY_EVALUABLE = "not_fully_evaluable"
    INFECTION = "infection"
    CONSOLIDATION = "consolidation"  # v2026


class RecommendationKey(StrEnum):
    """Management recommendation; values of the ontology `recommendation` field where it has one.

    The printed sentence lives with the physician-facing text.
    """

    COMPARISON_PRIOR = "comparison_prior"
    ADDITIONAL_IMAGING = "additional_imaging"  # engine only: lungs not fully evaluable
    LDCT_1_3M = "ldct_1_3m"
    ANNUAL_LDCT = "annual_ldct"
    LDCT_6M = "ldct_6m"
    LDCT_3M = "ldct_3m"
    CLINICAL_REFERRAL = "clinical_referral"  # e.g. bronchoscopy for a persistent airway nodule
    DIAGNOSTIC_WORKUP = "diagnostic_workup"  # engine only: the 4B / 4X list of the ontology
    # v2026
    ANNUAL_LDCT_REFERRAL = "annual_ldct_referral"  # suspected chronic nodular disease, category 2
    MULTIDISCIPLINARY = "multidisciplinary"  # 4B with a negative PET/CT
    REFERRAL_MULTIDISCIPLINARY = "referral_multidisciplinary"  # growing ground glass >= 30 mm
    DIAGNOSTIC_WORKUP_MULTIDISCIPLINARY = "diagnostic_workup_multidisciplinary"
    NOT_APPLICABLE = "not_applicable"


class Dims(BaseModel):
    """A `dims` field: long and short axis (mm); one axis when only one was read."""

    model_config = ConfigDict(frozen=True, extra="forbid")  # a stale field name fails

    long_mm: float = Field(gt=0)
    short_mm: float | None = Field(default=None, gt=0)


class NoduleInput(BaseModel):
    """One lesion as dictated (a nodule, an airway nodule or a cyst); None = not described.

    `lesion` selects the group of fields the table reads: `nodule.*`, `airway.*` or `cyst.*`.
    The size fields are `nodule.*` but are also read for a growing subsegmental airway nodule
    (P3).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")  # a stale field name fails

    id: str | None = None  # engine only: stable identity of the lesion
    lesion: Lesion = Lesion.NODULE
    # nodule.*
    attenuation: Attenuation | None = None
    size: Dims | None = None
    mean_diameter_mm: float | None = Field(default=None, gt=0)  # used when `size` is absent
    solid_component_mm: float | None = Field(default=None, gt=0)
    volume_mm3: float | None = Field(default=None, gt=0)
    solid_component_volume_mm3: float | None = Field(default=None, gt=0)
    solid_component_evolution: Evolution | None = None
    shape_2d: Shape2D | None = None
    margin: Margin | None = None
    fat: Fat | None = None
    calcification: Calcification | None = None
    calcification_pattern: tuple[CalcificationPattern, ...] = ()
    evolution: Evolution | None = None
    prior_size: Dims | None = None
    prior_category: Category | None = None  # falls back to the exam's prior category
    juxtapleural: Juxtapleural | None = None
    cavitary: bool = False
    suspicious_features: tuple[SuspiciousFeature, ...] = ()
    proven_benign: bool = False
    physician_category: Category | None = None  # the category the physician said
    # engine only: prior measurements beyond nodule.prior_size, and the pathway step
    prior_volume_mm3: float | None = Field(default=None, gt=0)
    prior_solid_component_mm: float | None = Field(default=None, gt=0)
    prior_solid_component_volume_mm3: float | None = Field(default=None, gt=0)
    follow_up_type: FollowUpType | None = None  # falls back to the exam's follow-up type
    # v2026; None = not said, which is not "no"
    pleural_contact: bool | None = None
    pleural_tenting: bool | None = None
    pet_ct_negative: bool = False
    resolved: bool = False
    # airway.*
    airway_nodule: AirwayNodule | None = None
    airway_evolution: Evolution | None = None
    airway_contains_air: bool = False  # air, no soft tissue: likely secretions (note 11c)
    # cyst.*
    cyst_type: CystType | None = None
    cyst_change: CystChange | None = None
    cyst_component: CystComponent | None = None  # v2026
    cyst_component_change: Evolution | None = None  # v2026


class ExamInput(BaseModel):
    """One low-dose CT screening exam."""

    model_config = ConfigDict(frozen=True, extra="forbid")  # a stale field name fails

    known_lung_cancer: bool = False  # no longer screening: not categorized (note 16)
    age: int | None = Field(default=None, ge=0)  # engine only; exam.age_50_80 when absent
    age_50_80: bool | None = None
    smoking_status: SmokingStatus | None = None
    pack_years: float | None = Field(default=None, ge=0)
    years_since_quit: float | None = Field(default=None, ge=0)
    exam_date: date | None = None  # engine only
    comparison: Comparison | None = None
    comparison_date: date | None = None
    prior_category: Category | None = None  # engine only: default for nodule.prior_category
    follow_up_type: FollowUpType | None = None
    follow_up_type_derived: bool = False  # engine only: from the two dates, not dictated
    lungs_fully_evaluable: FullyEvaluable | None = None  # None = not said: evaluable
    lungs_nodule_count: NoduleCount | None = None  # when absent, counted from `nodules`
    lungs_other_findings: tuple[OtherLungFinding, ...] = ()
    prior_category_0: bool | None = None  # v2026: prior exam was category 0, or unknown
    lungs_consolidation: Consolidation | None = None  # v2026
    lungs_chronic_nodular_disease: bool = False  # v2026
    nodules: tuple[NoduleInput, ...] = ()
    lymph_mediastinal_hilar: LymphNodes | None = None
    incidental_significant: bool = False  # S finding said by the physician
    aorta_ascending_diameter_mm: float | None = Field(default=None, gt=0)
    pulmonary_artery_diameter_mm: float | None = Field(default=None, gt=0)
    coronary_calcification: CoronaryCalcification | None = None
    bones_status: BonesStatus | None = None
    extrapulmonary_masses: tuple[str, ...] = ()  # fields that name a mass in another organ
    impression_category: Category | None = None  # the exam category the physician said


class GrowthCheck(BaseModel):
    """Measured change against the prior exam (ontology `measurement.growth`, ACR note 6)."""

    model_config = ConfigDict(frozen=True)

    unit: GrowthUnit  # mean diameters (mm), or volumes (mm3) when only volumes were read
    prior: float
    current: float
    delta: float
    interval_days: int | None
    exceeds_threshold: bool  # grew by more than the growth threshold of the unit
    within_window: bool | None  # interval <= 12 months; None = dates unknown
    is_growth: bool | None  # ACR growth; None = cannot tell without the interval


class NoduleAssessment(BaseModel):
    """Category of one lesion with the rules that fired."""

    model_config = ConfigDict(frozen=True)

    nodule_id: str | None
    position: int  # 1-based order in the exam; a display number, not an identity
    category: Category | None
    status: AssessmentStatus
    rules: list[RuleId] = Field(default_factory=list)
    mean_diameter_mm: float | None = None
    solid_component_mm: float | None = None
    evolution: Evolution | None = None  # the evolution the category was computed with
    growth: GrowthCheck | None = None
    growth_notice: Notice | None = None  # how the measured growth differs from the dictation
    solid_growth: GrowthCheck | None = None  # of the solid component of a part-solid nodule
    solid_growth_notice: Notice | None = None
    missing: list[str] = Field(default_factory=list)  # ontology field keys
    notices: list[Notice] = Field(default_factory=list)
    suggest_4x: bool = False
    category_mismatch: bool = False  # the physician's category differs from the computed one


class FollowUpWindow(BaseModel):
    """When the next low-dose CT is due, counted from this exam (ACR note 2)."""

    model_config = ConfigDict(frozen=True)

    months_min: int
    months_max: int
    earliest: date | None  # None without an exam date
    latest: date | None


class ExamAssessment(BaseModel):
    """Exam category, recommendation and suggestions (0 for infection, 4X and S: never set)."""

    model_config = ConfigDict(frozen=True)

    rules_version: str
    applicable: bool  # False for a known lung cancer (`not_applicable_when`)
    category: Category | None
    nodule_category: Category | None  # highest lesion category (note 1), before category 0
    rules: list[RuleId] = Field(default_factory=list)
    zero_reasons: list[ZeroReason] = Field(default_factory=list)  # reasons that set 0
    recommendation: RecommendationKey | None  # None while no category can be given
    nodules: list[NoduleAssessment] = Field(default_factory=list)
    complete: bool = True
    suggest_0: bool = False  # 0 is suggested, the lesion category kept
    suggested_zero_reasons: list[ZeroReason] = Field(default_factory=list)  # ... and why
    suggested_recommendation: RecommendationKey | None = None  # if the suggested 0 is taken
    suggested_follow_up: FollowUpWindow | None = None  # ... and its LDCT window
    suggest_4x: bool = False
    suggest_s: bool = False
    s_reasons: list[str] = Field(default_factory=list)  # ontology field keys
    notices: list[Notice] = Field(default_factory=list)
    category_mismatch: bool = False  # the physician's exam category differs
    consider_pet_ct: bool = False  # a solid nodule or solid component >= 8 mm
    follow_up: FollowUpWindow | None = None  # only when the recommendation is a scheduled LDCT
    nodule_count: NoduleCount = NoduleCount.NONE
    uspstf_eligible: bool | None = None  # None = not enough data; never blocks signing
    uspstf_missing: list[str] = Field(default_factory=list)  # ontology field keys
    ascending_aorta: VesselSize | None = None
    pulmonary_artery: VesselSize | None = None
    follow_up_type: FollowUpType | None = None
    follow_up_type_derived: bool = False
    # rules under the category that wait for a physician; P6: the S suggestion
    awaiting_review: list[RuleId] = Field(default_factory=list)
