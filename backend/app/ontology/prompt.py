"""LLM extraction prompt built from the ontology.

The template (prompts/extraction/<version>/system.template.md) holds the instructions that are
not vocabulary; every "phrase -> value" line and every allowed inference comes from the
ontology, so the prompt names exactly the values the schema accepts and the normalizer reads.
The app and the SLM benchmark both call ``system_prompt``.
"""

from pathlib import Path

from app.ontology.model import FieldKind, Ontology

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts" / "extraction"

EVIDENCE_NULL = 'Mọi trường "evidence" để null.'
EVIDENCE_QUOTE = (
    'Trường "evidence": chép nguyên văn cụm từ ngắn nhất trong lời bác sĩ làm căn cứ cho giá trị'
    " đó; giá trị null thì evidence cũng null."
)


def _vocabulary_line(onto: Ontology, key: str) -> str | None:
    spec = onto.field(key)
    if spec.prompt is None:
        return None
    pairs = []
    for value, val in spec.values.items():
        if not val.say:
            continue
        said = " / ".join(f'"{s}"' for s in val.say)
        shown = f'["{value}"]' if spec.kind is FieldKind.MULTI else value
        pairs.append(f"{said} -> {shown}")
    head = f"- {spec.prompt.title} ({spec.prompt.target}):"
    body = "; ".join(pairs) + "." if pairs else ""
    return " ".join(part for part in (head, body, *spec.prompt.notes) if part)


def vocabulary(onto: Ontology) -> str:
    """One line per prompted field: what the physician says -> the schema value."""
    lines = [_vocabulary_line(onto, key) for key in onto.fields]
    return "\n".join(line for line in lines if line)


def system_prompt(onto: Ontology, version: str = "v2", evidence: bool = True) -> str:
    """Render the extraction system prompt; ``evidence=False`` asks for null evidence."""
    template = (PROMPTS_DIR / version / "system.template.md").read_text(encoding="utf-8")
    fills = {
        "standard": f"{onto.standard.rules_version} (ontology {onto.ontology_version})",
        "schema_version": onto.extraction_schema_version,
        "evidence_rule": EVIDENCE_QUOTE if evidence else EVIDENCE_NULL,
        "vocabulary": vocabulary(onto),
        "inferences": "\n".join(f"- {i.prompt}" for i in onto.inferences) or "- (không có)",
    }
    out = template
    for name, text in fills.items():
        out = out.replace("{{" + name + "}}", text)
    if "{{" in out:
        raise ValueError(f"unfilled placeholder in prompt template {version}")
    return out.strip() + "\n"
