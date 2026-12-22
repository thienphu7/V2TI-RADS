"""TI-RADS (ACR 2017) as shared code uses it: LLM request and field definitions."""

from dataclasses import dataclass
from typing import Any

from app.domain.findings.fields import GLAND_FIELDS, NODULE_FIELDS, OTHER_FIELDS
from app.domain.findings.layout import TIRADS_LAYOUT, unit_of
from app.domain.report.render import DEFAULT_LABELS, DEFAULT_PHRASES
from app.domain.tirads.rules import TiradsRules
from app.forms import TIRADS_FORM_ID
from app.messages.vi import ACR_REFERENCE, ACR_TERMS, FIELD_LABELS, OPTION_LABELS, PATH_LABELS
from app.ontology import get_ontology
from app.ontology.prompt import extraction_request
from app.schemas.extraction import TiradsExtraction
from app.services.rads.base import LlmReader


@dataclass(frozen=True)
class TiradsSystem:
    """The TI-RADS form: rule set in force and version of its extraction prompt."""

    rules: TiradsRules
    prompt_version: str

    @property
    def form_id(self) -> str:
        """Id of the TI-RADS form pack."""
        return TIRADS_FORM_ID

    def reader(self) -> LlmReader:
        """The LLM request built from the ontology."""
        request = extraction_request(get_ontology(), self.prompt_version)
        return LlmReader(request, TiradsExtraction, "extraction")

    def field_definitions(self) -> dict[str, Any]:
        """Labels, options, ACR terms, points and constraints, all from the ontology."""
        rules = self.rules
        onto = get_ontology()
        specs = {
            **GLAND_FIELDS,
            **{f"nodule.{k}": v for k, v in NODULE_FIELDS.items()},
            **OTHER_FIELDS,
        }
        out = {}
        for key, spec in specs.items():
            cat = spec.acr_category
            options = [
                {
                    "value": value,
                    "label": label,
                    "acr_term": ACR_TERMS.get(cat, {}).get(value) if cat else None,
                    "points": rules.points.get(cat, {}).get(value) if cat else None,
                }
                for value, label in OPTION_LABELS.get(spec.key, {}).items()
            ]
            out[key] = {
                "key": spec.key,
                "kind": spec.kind.value,
                "acr_category": cat,
                "label": PATH_LABELS.get(key) or FIELD_LABELS.get(spec.key, key),
                "options": options,
                "unit": unit_of(key, spec.kind.value),
            }
        return {
            "fields": out,
            # sections and rows of the findings column (domain/findings/layout.py)
            "layout": TIRADS_LAYOUT,
            "acr_reference": ACR_REFERENCE,
            "rules_version": rules.rules_version,
            "ontology_version": f"{onto.ontology_version}+{onto.content_hash()}",
            "constraints": [
                {"id": c.id, "severity": c.severity, "source": c.source} for c in onto.constraints
            ],
            "tr_levels": [r.model_dump() for r in rules.tr_levels],
            "thresholds_mm": {k: v.model_dump() for k, v in rules.recommendations_mm.items()},
            # department FNA rules in force (empty when V2R_DEPARTMENT_RULES=off)
            "department_rules": [r.model_dump() for r in rules.fna_always],
            "follow_up_schedule": rules.follow_up_schedule,
            "default_phrases": DEFAULT_PHRASES,
            "default_labels": DEFAULT_LABELS,
        }
