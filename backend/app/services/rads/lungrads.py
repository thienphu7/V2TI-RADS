"""The Lung-RADS form as the case service uses it: pack ontology, field registry, rule set.

Read once at start from the pack folder (``data/forms/lungrads-2022/``) when ``V2R_FORMS`` lists
it. Lung-RADS is read by ASR + LLM only (ADR 0011 §6, ADR 0012 §2): nothing here reads the
transcript.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.domain.findings.registry import LONG_SHORT_AXES, FieldRegistry, registry_from_pack
from app.domain.lungrads.checks import field_key
from app.domain.lungrads.layout import CATEGORY_PATH, LUNGRADS_LAYOUT, S_PATH, unit_of
from app.domain.lungrads.rules import LungRadsRules, rules_from_ontology
from app.domain.report.lungrads import LungPackWording, wording_from_pack
from app.domain.report.lungrads_template import LungReportTemplate, LungTemplateKind
from app.forms import LUNGRADS_FORM_ID, pack_folder, pack_ontology
from app.forms.extraction import form_extraction_request
from app.forms.ontology import PackOntology
from app.messages.vi import AUDIT, LUNG_AXIS_LABELS, LUNG_LAYOUT_TEXT
from app.ontology import FieldKind
from app.schemas.findings import FieldValue
from app.schemas.lungrads import LungExtraction
from app.services.lungrads_templates import load_lung_templates
from app.services.rads.base import LlmReader


@dataclass(frozen=True)
class LungRadsSystem:
    """Everything the Lung-RADS form brings, built from its pack."""

    ontology: PackOntology
    registry: FieldRegistry
    rules: LungRadsRules
    # the report: wording of the pack ontology and the pack's templates (PR #92, #97)
    wording: LungPackWording
    templates: dict[str, LungReportTemplate]
    folder: Path

    @property
    def form_id(self) -> str:
        """Id of the Lung-RADS form pack."""
        return LUNGRADS_FORM_ID

    @classmethod
    def load(cls, forms_dir: str | Path) -> "LungRadsSystem":
        """Read the pack: ontology, registry, the engine's rule set, report wording, templates."""
        onto, raw = pack_ontology(forms_dir, LUNGRADS_FORM_ID)
        folder = pack_folder(forms_dir, LUNGRADS_FORM_ID)
        return cls(
            ontology=onto,
            registry=registry_from_pack(onto, LUNGRADS_FORM_ID),
            rules=rules_from_ontology(raw),
            wording=wording_from_pack(raw),
            templates=load_lung_templates(folder / "templates"),
            folder=folder,
        )

    def nodule_template(self) -> LungReportTemplate | None:
        """The built-in template a normal case moves to once it has a nodule."""
        return next((t for t in self.templates.values() if t.kind is LungTemplateKind.NODULE), None)

    @property
    def ontology_version(self) -> str:
        """Version and content hash of the ontology, as field definitions report it."""
        return f"{self.ontology.ontology_version}+{self.ontology.content_hash()}"

    def label(self, path: str) -> str:
        """Label of a concrete path (``nodules.3.size`` is labelled as ``nodule.size``)."""
        parts = path.split(".")
        if len(parts) == 2 and parts[0] == "nodules":
            return LUNG_LAYOUT_TEXT["nodule_tab"]
        key = field_key(path)
        field = self.ontology.fields.get(key)
        return field.label if field else path

    def describe(self, path: str, value: FieldValue) -> str:
        """A value as the audit trail and reminders print it."""
        if value is None:
            return AUDIT["value_unknown"]
        key = field_key(path)
        options = self.ontology.values_of(key) if key in self.ontology.fields else {}
        if isinstance(value, list):
            return ", ".join(options[v].label if v in options else v for v in value)
        if isinstance(value, dict):
            return " x ".join(f"{d:g}" for d in value.values() if d is not None) + " mm"
        if isinstance(value, str):
            return options[value].label if value in options else value
        return str(value)

    def reader(self) -> LlmReader:
        """The LLM request of the pack (prompt in the pack, owner decision 1)."""
        request = form_extraction_request(self.ontology, self.folder, LUNGRADS_FORM_ID)
        return LlmReader(request, LungExtraction, "lungrads_extraction")

    def field_definitions(self) -> dict[str, Any]:
        """Labels, options, layout and categories, all from the pack ontology."""
        onto = self.ontology
        out = {}
        for key, field in onto.fields.items():
            options = [
                {"value": value, "label": v.label, "acr_term": v.acr, "points": None}
                for value, v in onto.values_of(key).items()
            ]
            definition: dict[str, Any] = {
                "key": key,
                "kind": field.kind.value,
                "acr_category": None,
                "label": field.label,
                "options": options if field.kind in (FieldKind.CHOICE, FieldKind.MULTI) else [],
                "unit": unit_of(key, field.kind.value),
            }
            if field.kind is FieldKind.DIMS:
                definition["axes"] = [
                    {"key": axis, "label": LUNG_AXIS_LABELS[axis]} for axis in LONG_SHORT_AXES
                ]
            out[key] = definition
        categories = [
            {"code": c.code, "label": c.label, "management": " ".join(c.management.split())}
            for c in onto.categories()
        ]
        return {
            "fields": out,
            "layout": LUNGRADS_LAYOUT,
            "acr_reference": onto.standard.reference,
            "rules_version": self.rules.rules_version,
            "ontology_version": self.ontology_version,
            "constraints": [
                {"id": c.get("id"), "severity": c.get("severity"), "source": c.get("source")}
                for c in onto.constraints
            ],
            "default_phrases": {},
            "default_labels": {},
            "lungrads": {
                "category_path": CATEGORY_PATH,
                "s_path": S_PATH,
                "categories": categories,
            },
        }
