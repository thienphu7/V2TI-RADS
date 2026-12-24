"""Write (or check) every file generated from the ontology.

Usage (from the repository root):
  uv run --all-extras python -m app.forms.tirads.export          # rewrite generated files
  uv run --all-extras python -m app.forms.tirads.export --check  # exit 1 if any is stale
"""

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

from app.forms.tirads import REPO_ROOT, Ontology, get_ontology
from app.forms.tirads.artifacts import (
    GENERATED_NOTE,
    assessment_schema,
    cypher_graph,
    extraction_schema,
    rules_document,
)
from app.forms.tirads.prompt import system_prompt

PROMPT_VERSION = "v2"
PACK = "data/forms/tirads-acr-2017"


def _json(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _prompt_file(onto: Ontology, evidence: bool) -> str:
    header = (
        f"<!--\n{GENERATED_NOTE}\nTemplate: {PACK}/prompts/extraction/{PROMPT_VERSION}/"
        f"system.template.md\nontology {onto.ontology_version} ({onto.content_hash()}),"
        f" schema tirads_extraction {onto.extraction_schema_version}\n-->\n\n"
    )
    return header + system_prompt(onto, PROMPT_VERSION, evidence=evidence)


GENERATED: dict[str, Callable[[Ontology], str]] = {
    f"{PACK}/schemas/tirads_extraction.schema.json": lambda o: _json(extraction_schema(o)),
    f"{PACK}/schemas/tirads_rules.json": lambda o: _json(rules_document(o)),
    f"{PACK}/schemas/tirads_assessment.schema.json": lambda o: _json(assessment_schema(o)),
    f"{PACK}/generated/tirads.cypher": cypher_graph,
    f"{PACK}/prompts/extraction/{PROMPT_VERSION}/system.md": lambda o: _prompt_file(o, True),
    "eval/slm/system_prompt.md": lambda o: _prompt_file(o, False),
}


def _targets(root: Path) -> list[str]:
    """Generated files that belong in this checkout.

    The benchmark copy of the prompt only exists where the SLM benchmark (eval/slm) does, so a
    checkout without the benchmark is not reported stale for it.
    """
    return [rel for rel in GENERATED if (root / rel).parent.is_dir() or not rel.startswith("eval/")]


def stale_files(onto: Ontology, root: Path = REPO_ROOT) -> list[str]:
    """Generated files whose committed content differs from the ontology."""
    out = []
    for rel in _targets(root):
        build = GENERATED[rel]
        path = root / rel
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current != build(onto):
            out.append(rel)
    return out


def write_all(onto: Ontology, root: Path = REPO_ROOT) -> list[str]:
    """Rewrite every generated file; returns the ones that changed."""
    changed = stale_files(onto, root)
    for rel in changed:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(GENERATED[rel](onto), encoding="utf-8", newline="\n")
    return changed


def main() -> None:
    """CLI entry point."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="only report stale files")
    args = ap.parse_args()
    onto = get_ontology()
    if args.check:
        stale = stale_files(onto)
        for rel in stale:
            sys.stderr.write(f"stale: {rel} (run `make ontology`)\n")
        raise SystemExit(1 if stale else 0)
    for rel in write_all(onto):
        sys.stdout.write(f"wrote {rel}\n")


if __name__ == "__main__":
    main()
