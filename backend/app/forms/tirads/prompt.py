"""SLM extraction prompt built from the ontology.

The template (prompts/extraction/<version>/system.template.md) holds the instructions that are
not vocabulary; every "phrase -> value" line and every allowed inference comes from the
ontology, so the prompt names exactly the values the schema accepts and the normalizer reads.
The app and the SLM benchmark both call ``system_prompt``; ``extraction_request`` bundles the
prompt with the few-shot turns, schema and decoding options exactly as the benchmark sends them.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.forms.tirads.model import FieldKind, Ontology

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts" / "extraction"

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


# Decoding options of the SLM benchmark (eval/slm/prompt.py). The app sends the same ones so that
# a model's benchmark score holds in the app; changing them changes the request version.
SLM_OPTIONS: dict[str, int | float] = {
    "temperature": 0,
    "seed": 0,
    "num_ctx": 8192,
    "num_predict": 3072,
}
USER_PREFIX = "Lời bác sĩ:\n"


@dataclass(frozen=True)
class ExtractionRequest:
    """Everything an SLM receives besides the transcript, and the version that identifies it."""

    system: str
    few_shot: tuple[dict[str, str], ...]
    schema: dict[str, Any]
    options: dict[str, int | float]
    version: str

    def messages(self, transcript: str) -> list[dict[str, str]]:
        """Chat messages for one transcript (lines joined by newlines)."""
        return [
            {"role": "system", "content": self.system},
            *self.few_shot,
            {"role": "user", "content": USER_PREFIX + transcript},
        ]


def few_shot_turns(examples: list[dict[str, Any]]) -> tuple[dict[str, str], ...]:
    """Few-shot examples ({input, gold}) as user/assistant turns."""
    turns: list[dict[str, str]] = []
    for ex in examples:
        turns.append({"role": "user", "content": USER_PREFIX + ex["input"]})
        turns.append({"role": "assistant", "content": json.dumps(ex["gold"], ensure_ascii=False)})
    return tuple(turns)


def request_version(
    onto: Ontology,
    system: str,
    schema: dict[str, Any],
    few_shot: tuple[dict[str, str], ...],
    options: dict[str, int | float],
) -> str:
    """Version of an SLM request; the benchmark's PROMPT_VERSION uses the same formula."""
    digest = hashlib.sha256(
        json.dumps(
            {"system": system, "schema": schema, "few_shot": list(few_shot), "options": options},
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()[:8]
    return f"onto{onto.ontology_version}-{digest}"


def extraction_request(onto: Ontology, version: str = "v2") -> ExtractionRequest:
    """The app's SLM request: the benchmark prompt (null evidence), few-shot cases and schema."""
    from app.forms.tirads.artifacts import extraction_schema  # avoid an import cycle at load time

    path = PROMPTS_DIR / version / "few_shots.jsonl"
    examples = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    system = system_prompt(onto, version, evidence=False)
    schema = extraction_schema(onto)
    few = few_shot_turns(examples)
    options = dict(SLM_OPTIONS)
    return ExtractionRequest(
        system=system,
        few_shot=few,
        schema=schema,
        options=options,
        version=request_version(onto, system, schema, few, options),
    )
