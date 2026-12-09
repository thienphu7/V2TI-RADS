"""The Lung-RADS form as the case service uses it: pack ontology, field registry, rule set.

Read once at start from the pack folder (``data/forms/lungrads-2022/``) when ``V2T_FORMS`` lists
it. Lung-RADS is read by ASR + LLM only (ADR 0011 §6, ADR 0012 §2): nothing here reads the
transcript.
"""

from dataclasses import dataclass
from pathlib import Path

from app.domain.findings.registry import FieldRegistry, registry_from_pack
from app.domain.lungrads.checks import field_key
from app.domain.lungrads.rules import LungRadsRules, rules_from_ontology
from app.domain.report.lungrads import LungPackWording, wording_from_pack
from app.domain.report.lungrads_template import LungReportTemplate, LungTemplateKind
from app.forms import LUNGRADS_FORM_ID, pack_folder, pack_ontology
from app.forms.extraction import form_extraction_request
from app.forms.ontology import PackOntology
from app.messages.vi import AUDIT, LUNG_LAYOUT_TEXT
from app.ontology.prompt import ExtractionRequest
from app.schemas.findings import FieldValue
from app.services.lungrads_templates import load_lung_templates


@dataclass(frozen=True)
class LungRadsForm:
    """Everything the Lung-RADS form brings, built from its pack."""

    ontology: PackOntology
    registry: FieldRegistry
    rules: LungRadsRules
    # the report: wording of the pack ontology and the pack's templates (PR #92, #97)
    wording: LungPackWording
    templates: dict[str, LungReportTemplate]

    @classmethod
    def load(cls, forms_dir: str | Path) -> "LungRadsForm":
        """Read the pack: ontology, registry, the engine's rule set, report wording, templates."""
        onto, raw = pack_ontology(forms_dir, LUNGRADS_FORM_ID)
        return cls(
            ontology=onto,
            registry=registry_from_pack(onto, LUNGRADS_FORM_ID),
            rules=rules_from_ontology(raw),
            wording=wording_from_pack(raw),
            templates=load_lung_templates(pack_folder(forms_dir, LUNGRADS_FORM_ID) / "templates"),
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

    def extraction_request(self, forms_dir: Path) -> ExtractionRequest:
        """The LLM request of the Lung-RADS pack (prompt in the pack, owner decision 1)."""
        return form_extraction_request(
            self.ontology, forms_dir / LUNGRADS_FORM_ID, LUNGRADS_FORM_ID
        )
