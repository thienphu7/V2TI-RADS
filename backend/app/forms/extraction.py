"""The LLM request of a form pack read by the LLM only (Lung-RADS; ADR 0012 §2, ADR 0013).

The prompt template lives in the pack (``prompts/extraction/<version>/system.template.md`` with
``few_shots.jsonl``); every field line, value, spoken phrase and inference hint comes from the
pack ontology, so the prompt names exactly the keys and values the JSON schema accepts. The
request reuses the TI-RADS ``ExtractionRequest`` shape and decoding options, so the same model
and runner serve both forms (owner decision 8).
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from app.domain.common.registry import LESION_PREFIX, LONG_SHORT_AXES
from app.forms.fields import FieldKind
from app.forms.ontology import PackField, PackOntology
from app.forms.request import SLM_OPTIONS, ExtractionRequest, few_shot_turns

# the order gives the clinical diagnosis; the LLM is not asked for it
NOT_ASKED = frozenset({"exam.clinical_diagnosis"})
_KIND_HINT = {
    FieldKind.FLAG: "true / false",
    FieldKind.NUMBER: "số",
    FieldKind.TEXT: "chuỗi ngắn",
}


def asked_fields(onto: PackOntology) -> tuple[dict[str, PackField], dict[str, PackField]]:
    """Exam fields by path and nodule fields by key (without ``nodule.``) the LLM may fill."""
    exam: dict[str, PackField] = {}
    nodule: dict[str, PackField] = {}
    for key, spec in onto.fields.items():
        if key in NOT_ASKED:
            continue
        if key.startswith(LESION_PREFIX):
            nodule[key.removeprefix(LESION_PREFIX)] = spec
        else:
            exam[key] = spec
    return exam, nodule


def _value_schema(onto: PackOntology, key: str, spec: PackField) -> dict[str, Any]:
    if spec.kind is FieldKind.CHOICE:
        return {"type": "string", "enum": list(onto.values_of(key))}
    if spec.kind is FieldKind.MULTI:
        return {"type": "array", "items": {"type": "string", "enum": list(onto.values_of(key))}}
    if spec.kind is FieldKind.FLAG:
        return {"type": "boolean"}
    if spec.kind is FieldKind.NUMBER:
        return {"type": "number"}
    if spec.kind is FieldKind.DIMS:
        axes = spec.axes or LONG_SHORT_AXES
        return {
            "type": "object",
            "properties": {axis: {"type": "number"} for axis in axes},
            "required": [axes[0]],
            "additionalProperties": False,
        }
    return {"type": "string"}


def _entries(onto: PackOntology, fields: dict[str, PackField], prefix: str) -> dict[str, Any]:
    props = {
        name: {
            "type": "object",
            "properties": {
                "value": _value_schema(onto, prefix + name, spec),
                "quote": {"type": ["string", "null"]},
            },
            "required": ["value", "quote"],
            "additionalProperties": False,
        }
        for name, spec in fields.items()
    }
    return {"type": "object", "properties": props, "additionalProperties": False}


def extraction_schema(onto: PackOntology, form_id: str) -> dict[str, Any]:
    """JSON schema of the LLM answer (owner decision 1): ``{fields, nodules[{quote, fields}]}``."""
    exam, nodule = asked_fields(onto)
    version = onto.extraction_schema_version
    name = form_id.split("-")[0]
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"voice2rads/{name}_extraction/{version}",
        "type": "object",
        "properties": {
            "schema_version": {"type": "string", "const": version},
            "fields": _entries(onto, exam, ""),
            "nodules": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "quote": {"type": ["string", "null"]},
                        "fields": _entries(onto, nodule, LESION_PREFIX),
                    },
                    "required": ["quote", "fields"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["schema_version", "fields", "nodules"],
        "additionalProperties": False,
    }


def _field_line(onto: PackOntology, name: str, key: str, spec: PackField) -> str:
    """``- key (label): "phrase" -> value; value = label. notes`` for one field."""
    head = f"- {name} ({spec.prompt.title if spec.prompt else spec.label})"
    if spec.kind in (FieldKind.CHOICE, FieldKind.MULTI):
        pairs = []
        for value, val in onto.values_of(key).items():
            shown = f'["{value}"]' if spec.kind is FieldKind.MULTI else value
            said = " / ".join(f'"{s}"' for s in val.say)
            pairs.append(f"{said} -> {shown}" if said else f"{shown} = {val.label}")
        body = "; ".join(pairs) + "."
    elif spec.kind is FieldKind.DIMS:
        sizes = ", ".join(f'"{axis}": số' for axis in spec.axes or LONG_SHORT_AXES)
        body = f"{{{sizes}}}."
    else:
        body = _KIND_HINT[spec.kind] + "."
    notes = spec.prompt.notes if spec.prompt else ()
    return " ".join(part for part in (f"{head}:", body, *notes) if part)


def system_prompt(onto: PackOntology, template: str) -> str:
    """Fill the pack's prompt template from its ontology."""
    exam, nodule = asked_fields(onto)
    hints = [f"- {i.id}: {i.prompt}" for i in onto.inferences if i.prompt]
    fills = {
        "standard": f"{onto.standard.rules_version} (ontology {onto.ontology_version})",
        "schema_version": onto.extraction_schema_version,
        "exam_fields": "\n".join(_field_line(onto, k, k, s) for k, s in exam.items()),
        "nodule_fields": "\n".join(
            _field_line(onto, k, LESION_PREFIX + k, s) for k, s in nodule.items()
        ),
        "inferences": "\n".join(hints) or "- (không có)",
    }
    out = template
    for name, text in fills.items():
        out = out.replace("{{" + name + "}}", text)
    if "{{" in out:
        raise ValueError("unfilled placeholder in the pack's prompt template")
    return out.strip() + "\n"


def form_extraction_request(
    onto: PackOntology, form_dir: Path, form_id: str, version: str = "v1"
) -> ExtractionRequest:
    """The LLM request of a pack: its prompt, few-shot turns, answer schema and options."""
    folder = form_dir / "prompts" / "extraction" / version
    template = (folder / "system.template.md").read_text(encoding="utf-8")
    shots = folder / "few_shots.jsonl"
    lines = shots.read_text(encoding="utf-8").splitlines() if shots.exists() else []
    few = few_shot_turns([json.loads(x) for x in lines if x.strip()])
    system = system_prompt(onto, template)
    schema = extraction_schema(onto, form_id)
    options = dict(SLM_OPTIONS)
    digest = hashlib.sha256(
        json.dumps(
            {"system": system, "schema": schema, "few_shot": list(few), "options": options},
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()[:8]
    return ExtractionRequest(
        system=system,
        few_shot=few,
        schema=schema,
        options=options,
        version=f"{form_id}-onto{onto.ontology_version}-{version}-{digest}",
    )
