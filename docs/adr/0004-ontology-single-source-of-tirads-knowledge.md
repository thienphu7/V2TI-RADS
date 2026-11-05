# 4. One ontology as the source of ACR TI-RADS knowledge

Date: 2026-11-05

## Status

Proposed (changes CONVENTIONS §2 and §7; needs the approval of all three team members)

## Context

The project brief asks for the extracted findings to be checked against a knowledge graph
(ontology) of ACR TI-RADS. ADR 0003 gave every fact a single home, but the homes were seven
files in four formats: points in `tirads_rules.json`, labels and ACR terms in `messages/vi.py`,
phrase patterns in `lexicon.py`, report phrases in `render.py`, conflict rules in
`validation.py`, enums in the extraction JSON Schema and again in Pydantic `Literal`s, and the
vocabulary a third time in the SLM benchmark prompt, dataset builder and scorer. Tests caught
some drift (schema enums vs labels) but not the rest: the prompt could teach the LLM a phrase
the normalizer did not read, and the rules file already disagreed with the version the code
reported.

## Decision

1. `data/ontology/tirads.yaml` holds the knowledge: fields, values with labels, ACR terms,
   points, report phrases, prompt phrases, dictation patterns and ASR confusions; scoring rules;
   inference rules; constraints. It is loaded and validated by `backend/app/ontology/`.
2. Code derives from it at runtime: scoring rules, the normalizer vocabulary, field registry,
   labels, report phrases, consistency checks and the prompt. Grammar stays in code.
3. Files other tools read (extraction schema, rules JSON, prompts, Cypher graph) are generated
   by `make ontology` and committed; `make check` fails when one is stale.
4. The SLM benchmark uses the app's prompt and schema builders, looks gold values up in the
   ontology, scores from it, and versions runs by a hash of prompt and schema.
5. Constraints are declarative (`if` / `forbid`), each with an ACR source, and are both
   physician checks and a benchmark metric. New: `ANECHOIC_NOT_CYSTIC`, `PREDOMINANT_NOT_MIXED`.
6. YAML (PyYAML) is used for the ontology so that the domain engineer can comment and review it;
   generated files stay JSON.
7. A Neo4j export is generated for the knowledge-graph demo; the app does not depend on Neo4j.

## Consequences

- Changing a value, phrase, threshold or rule is one edit plus `make ontology`.
- `messages/vi.py` still is the only module code imports physician text from, but domain
  labels and constraint messages now originate in the ontology. `domain/` imports
  `app.ontology`, which reads one packaged data file once at import.
- The fact table in ADR 0003 is superseded: all rows except "Report sentences" (structure) and
  "Expected results of the handoff cases" now point at the ontology.
- Prompt `v1` (an empty placeholder) is replaced by `v2`, generated from the ontology.
- Writing the prompt test exposed a normalizer bug: old-style tone fixing rewrote "toàn" and
  "ngoài" mid-word, so patterns with "hoàn toàn", "toàn bộ" or "ra ngoài" never matched. Fixed
  in `text.py`; benchmark scores of the rule-based extractor are unchanged.
