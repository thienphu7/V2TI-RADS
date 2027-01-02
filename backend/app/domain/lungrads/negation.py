"""Which Lung-RADS values say "nothing abnormal", for the check of denied findings."""

from collections.abc import Mapping

from app.domain.common.negation import DenialCheck
from app.forms.ontology import PackOntology
from app.schemas.findings import FieldValue

# values that say "nothing abnormal"; "không" belongs in their quote
NORMAL: Mapping[str, frozenset[FieldValue]] = {
    "exam.known_lung_cancer": frozenset({False}),
    "incidental.significant": frozenset({False}),
    "lungs.nodule_count": frozenset({"none"}),
    "lungs.other_findings": frozenset(),
    "lungs.consolidation": frozenset({"none"}),
    "lungs.chronic_nodular_disease": frozenset({False}),
    "nodule.margin": frozenset({"smooth"}),
    "nodule.fat": frozenset({"absent"}),
    "nodule.calcification": frozenset({"none"}),
    "nodule.calcification_pattern": frozenset(),
    "nodule.cavitary": frozenset({False}),
    "nodule.juxtapleural": frozenset({"none"}),
    "nodule.pleural_contact": frozenset({False}),
    "nodule.pleural_tenting": frozenset({False}),
    "nodule.suspicious_features": frozenset(),
    "airway.nodule": frozenset({"none"}),
    "cyst.type": frozenset(),
    "cyst.component": frozenset({"none"}),
    "pleura.status": frozenset({"normal"}),
    "pleura.findings": frozenset(),
    "lymph.mediastinal_hilar": frozenset({"absent"}),
    "heart.status": frozenset({"normal"}),
    "aorta.status": frozenset({"normal"}),
    "aorta.wall_calcification": frozenset({False}),
    "coronary.calcification": frozenset({"none"}),
    "esophagus.status": frozenset({"normal"}),
    "bones.status": frozenset({"normal"}),
    "soft_tissue.status": frozenset({"normal"}),
    "breast.status": frozenset({"normal"}),
    "neck_base.status": frozenset({"normal"}),
    "adrenal.status": frozenset({"normal"}),
    "devices.status": frozenset({"none"}),
}


def lung_denials(onto: PackOntology) -> DenialCheck:
    """The check of denied findings for a Lung-RADS form."""
    return DenialCheck(onto, NORMAL, all_normal=True)
