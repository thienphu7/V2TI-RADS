"""Pydantic mirror of data/schemas/tirads_extraction.schema.json (version 1.3).

The rule-based extractor and a future SLM extractor both produce this contract. The schema file
and every enum come from the ontology (data/ontology/tirads.yaml); the Literal types are kept
for static typing and ``tests/unit/test_ontology.py`` fails when one of them no longer equals
the ontology, so the SLM benchmark and the app cannot drift apart.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Lobe = Literal["right", "left", "isthmus"]
Segment = Literal["upper", "middle", "lower", "scattered"]
Composition = Literal[
    "cystic", "spongiform", "mixed_cystic_solid", "solid", "indeterminate_calcification"
]
Predominant = Literal["solid", "cystic"]
Echogenicity = Literal[
    "anechoic", "hyperechoic", "isoechoic", "hypoechoic", "very_hypoechoic", "indeterminate"
]
Shape = Literal["wider_than_tall", "taller_than_wide"]
Margin = Literal[
    "smooth", "ill_defined", "lobulated", "irregular", "extrathyroidal_extension", "indeterminate"
]
Definition = Literal["well_defined", "ill_defined"]
EchogenicFocus = Literal[
    "none",
    "large_comet_tail",
    "macrocalcifications",
    "peripheral_calcifications",
    "punctate_echogenic_foci",
]
TrLevel = Literal["TR1", "TR2", "TR3", "TR4", "TR5"]
NonMassKind = Literal["hypoechoic_band", "hypoechoic_area"]
LymphImpression = Literal["normal", "reactive", "indeterminate", "suspicious"]
PostopProcedure = Literal["total", "right_lobectomy", "left_lobectomy"]
PostopRemnant = Literal["none", "present"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LobeSize(_Strict):
    """Lobe dimensions in mm."""

    length_mm: float | None = None
    width_mm: float | None = None
    ap_mm: float | None = None


class Gland(_Strict):
    """Whole-gland assessment."""

    right_lobe: LobeSize = LobeSize()
    left_lobe: LobeSize = LobeSize()
    right_lobe_volume_ml: float | None = None
    left_lobe_volume_ml: float | None = None
    isthmus_thickness_mm: float | None = None
    echotexture: Literal["homogeneous", "hypo_heterogeneous", "heterogeneous"] | None = None
    vascularity: Literal["normal", "increased", "markedly_increased"] | None = None
    moves_on_swallowing: bool | None = None


class Location(_Strict):
    """Nodule location."""

    lobe: Lobe | None = None
    segment: Segment | None = None
    relation: str | None = None
    evidence: str | None = None


class NoduleSize(_Strict):
    """Nodule dimensions in mm."""

    length_mm: float | None = None
    width_mm: float | None = None
    ap_mm: float | None = None
    evidence: str | None = None


class CompositionField(_Strict):
    """Composition value with evidence."""

    value: Composition | None = None
    evidence: str | None = None


class PredominantField(_Strict):
    """Main part of a mixed nodule with evidence."""

    value: Predominant | None = None
    evidence: str | None = None


class EchogenicityField(_Strict):
    """Echogenicity value with evidence."""

    value: Echogenicity | None = None
    evidence: str | None = None


class ShapeField(_Strict):
    """Shape value with evidence."""

    value: Shape | None = None
    evidence: str | None = None


class MarginField(_Strict):
    """Margin value with evidence."""

    value: Margin | None = None
    evidence: str | None = None


class DefinitionField(_Strict):
    """Definition (giới hạn rõ / không rõ, not scored) with evidence."""

    value: Definition | None = None
    evidence: str | None = None


class EchogenicFociField(_Strict):
    """Echogenic foci (additive) with evidence."""

    value: list[EchogenicFocus] | None = None
    evidence: str | None = None


class PhysicianTiradsField(_Strict):
    """TI-RADS level stated by the physician."""

    value: TrLevel | None = None
    evidence: str | None = None


class Nodule(_Strict):
    """One nodule as described in the dictation."""

    nodule_id: int
    location: Location = Location()
    size: NoduleSize = NoduleSize()
    volume_ml: float | None = None
    composition: CompositionField = CompositionField()
    predominant: PredominantField = PredominantField()
    echogenicity: EchogenicityField = EchogenicityField()
    shape: ShapeField = ShapeField()
    margin: MarginField = MarginField()
    definition: DefinitionField = DefinitionField()
    echogenic_foci: EchogenicFociField = EchogenicFociField()
    foci_unspecified: bool | None = None
    physician_tirads: PhysicianTiradsField = PhysicianTiradsField()
    other_description: str | None = None


class NonMassLesion(_Strict):
    """Hypoechoic band or area that does not form a mass; never scored."""

    kind: NonMassKind
    location: Location = Location()
    size: NoduleSize = NoduleSize()
    margin: MarginField = MarginField()
    definition: DefinitionField = DefinitionField()


class LymphSide(_Strict):
    """Cervical lymph nodes on one side."""

    impression: LymphImpression | None = None
    description: str | None = None


class LymphNodes(_Strict):
    """Cervical lymph nodes per side."""

    right: LymphSide = LymphSide()
    left: LymphSide = LymphSide()
    unsided_description: str | None = None


class Postop(_Strict):
    """Thyroid surgery the physician reports (a post-operative exam)."""

    procedure: PostopProcedure | None = None
    remnant: PostopRemnant | None = None
    bed: str | None = None


class TiradsExtraction(_Strict):
    """Extraction contract, schema version 1.3: every field of the TI-RADS form (ADR 0011)."""

    schema_version: Literal["1.3"] = "1.3"
    gland: Gland = Gland()
    nodules: list[Nodule] = []
    non_mass_lesions: list[NonMassLesion] = []
    lymph_nodes: LymphNodes = LymphNodes()
    comparison: str | None = None
    postop: Postop = Postop()
    other_findings: str | None = None
    physician_impression: str | None = None
