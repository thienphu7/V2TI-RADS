"""The ontology of a form pack (``data/forms/<form_id>/ontology.yaml``), read leniently.

The TI-RADS ontology has its own strict model (``app.forms.tirads``); a pack ontology is read here
with the parts the app uses typed (fields, values, categories, inferences, constraints) and
everything else kept as written, so a pack's author can add review notes and open questions
without a code change. Each file is parsed once per process (``load_pack_ontology``); like the
pack itself, an unreadable ontology stops the start instead of failing a physician later.
"""

import hashlib
import json
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.forms.fields import FieldKind

ONTOLOGY_FILE = "ontology.yaml"
# `values_from` naming the category list instead of another field
CATEGORIES_SOURCE = "assessment.categories"


class _Lenient(BaseModel):
    model_config = ConfigDict(frozen=True, extra="allow")


class PackValue(_Lenient):
    """One allowed value of a pack field."""

    label: str
    acr: str | None = None
    report: str | None = None
    say: tuple[str, ...] = ()
    asr: tuple[str, ...] = ()
    benign: bool = False


class PackPrompt(_Lenient):
    """How a field is explained to the LLM."""

    title: str
    target: str
    notes: tuple[str, ...] = ()


class PackField(_Lenient):
    """A report field of the pack: kind, label, values and how the LLM is told about it."""

    label: str
    kind: FieldKind
    description: str | None = None
    eval: str | None = None
    prompt: PackPrompt | None = None
    values: dict[str, PackValue] = Field(default_factory=dict)
    values_from: str | None = None
    # axes of a dims field in print order; None: long and short axis
    axes: tuple[str, ...] | None = Field(default=None, exclude_if=lambda v: v is None)
    # printed before a value whose phrase does not say what it is of ("T2W" before "4/5")
    report_label: str | None = Field(default=None, exclude_if=lambda v: v is None)
    lung_rads_input: bool = False


class PackStandard(_Lenient):
    """The guideline the pack encodes."""

    rules_version: str
    source: str
    reference: str | None = None
    modality: str | None = None
    technique_default: str | None = None


class PackCategory(_Lenient):
    """One assessment category with its management text."""

    code: str
    rank: int
    name: str
    label: str
    management: str = ""
    # texts that replace `management` for a recommendation (its key)
    managements: Mapping[str, str] = {}
    recommendations: tuple[str, ...] = ()


class PackInference(_Lenient):
    """An inference the LLM prompt states (the app never applies it to the transcript)."""

    id: str
    issue: str | None = None
    prompt: str | None = None
    message: str | None = None


class PackOntology(_Lenient):
    """A pack ontology: typed where the app reads it, the rest kept as written."""

    ontology_version: str
    extraction_schema_version: str
    standard: PackStandard
    fields: dict[str, PackField]
    assessment: dict[str, Any] = Field(default_factory=dict)
    inferences: tuple[PackInference, ...] = ()
    constraints: tuple[dict[str, Any], ...] = ()
    open_questions: tuple[dict[str, Any], ...] = ()

    def field(self, key: str) -> PackField:
        """A field by its full key (``nodule.margin``, ``exam.comparison``)."""
        return self.fields[key]

    def categories(self) -> list[PackCategory]:
        """Assessment categories in rank order."""
        rows = self.assessment.get("categories") or []
        return sorted((PackCategory.model_validate(r) for r in rows), key=lambda c: c.rank)

    def values_of(self, key: str) -> dict[str, PackValue]:
        """Allowed values of a field, following ``values_from`` (another field or the categories).

        A flag, number, text or dims field has none.
        """
        spec = self.fields[key]
        if spec.values_from == CATEGORIES_SOURCE:
            return {c.code: PackValue(label=c.label) for c in self.categories()}
        if spec.values_from:
            return self.values_of(spec.values_from)
        return dict(spec.values)

    def content_hash(self) -> str:
        """Short hash of the whole ontology, to tell two versions apart."""
        text = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


class PackOntologyError(Exception):
    """A pack ontology is missing or invalid; raised at start, never during a case."""


def parse_pack_ontology(data: Mapping[str, Any]) -> PackOntology:
    """Validate a parsed ontology mapping."""
    try:
        return PackOntology.model_validate(dict(data))
    except ValidationError as exc:
        raise PackOntologyError(f"Pack ontology is invalid: {exc}") from exc


@lru_cache
def read_pack_ontology(path: Path) -> tuple[PackOntology, dict[str, Any]]:
    """The ontology of a pack folder and its raw mapping (the engines read their numbers there).

    Cached per file: packs are static knowledge shipped with the code.
    """
    file = path / ONTOLOGY_FILE
    if not file.is_file():
        raise PackOntologyError(f"No ontology in form pack {path.name}: {file} not found")
    try:
        raw = yaml.safe_load(file.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise PackOntologyError(f"Ontology of form pack {path.name} is invalid: {exc}") from exc
    if not isinstance(raw, dict):
        raise PackOntologyError(f"Ontology of form pack {path.name} is not a mapping")
    return parse_pack_ontology(raw), raw
