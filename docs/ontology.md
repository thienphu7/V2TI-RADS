# TI-RADS ontology

`data/forms/tirads-acr-2017/ontology.yaml` is the one place where the project's ACR TI-RADS knowledge lives.
Everything that used to repeat that knowledge is now derived from it, so a change is made once
and every consumer follows.

## What it contains

| Section | Holds | Example |
| --- | --- | --- |
| `standard` | Guideline version and reference | `ACR-TIRADS-2017/1.2` |
| `fields` | Every report field: kind, label, ACR category, values | `nodule.margin` |
| `fields.*.values` | Per value: label, ACR term, points, report phrase, prompt phrases (`say`), dictation patterns, ASR confusions (`asr`), flags | `irregular`: 2 points, "bờ không đều" |
| `scoring` | Categories, additive foci, exempt compositions, undescribed defaults, TR levels, size thresholds, follow-up schedule | TR4: FNA ≥ 15 mm |
| `inferences` | What may be read from dictation that does not say it outright | N01: "nhân giảm âm" → solid |
| `constraints` | Value combinations that contradict ACR | spongiform + taller-than-wide |

The loader (`backend/app/forms/tirads/`) validates the knowledge itself: a constraint or default
that names a value that does not exist, a scored value without points, or a category list that
does not match the ACR fields stops the app at start-up and fails CI.

## What is derived from it

```mermaid
flowchart LR
  O[data/forms/tirads-acr-2017/ontology.yaml] --> R[Scoring rules<br/>domain/tirads/rules.py]
  O --> L[Dictation normalizer<br/>domain/tirads/dictation/lexicon.py]
  O --> V[Consistency checks<br/>domain/tirads/validation.py]
  O --> M[Labels, ACR terms<br/>messages/tirads.py, /field-definitions]
  O --> T[Report phrases<br/>domain/tirads/render.py]
  O --> P[SLM prompt<br/>prompts/extraction/v2]
  O --> S[Extraction JSON Schema]
  O --> B[SLM benchmark<br/>eval/slm: prompt, gold, scorer]
  O --> G[Neo4j graph<br/>generated/tirads.cypher]
```

At runtime the app reads the YAML directly. Files that tools outside the app need are generated
and committed; `make ontology` rewrites them and `make check` fails when one is stale:

| Generated file | Used by |
| --- | --- |
| `data/forms/tirads-acr-2017/schemas/tirads_extraction.schema.json` | Ollama `format`, contract tests, reviewers |
| `data/forms/tirads-acr-2017/schemas/tirads_rules.json` | People and tools that want the rules without Python |
| `data/forms/tirads-acr-2017/prompts/extraction/v2/system.md` | The app's extraction prompt (with evidence quotes) |
| `eval/slm/system_prompt.md` | The benchmark prompt (evidence null), for review |
| `data/forms/tirads-acr-2017/generated/tirads.cypher` | Neo4j knowledge-graph demo |

## How the pieces stay in agreement

- **Prompt ↔ normalizer.** Every `say` phrase the prompt teaches the SLM is dictated through the
  rule-based extractor in `tests/unit/test_ontology.py` and must come back as the same value.
- **Schema ↔ app.** Schema enums are generated; the Pydantic `Literal` types are checked against
  the ontology.
- **Benchmark ↔ app.** The benchmark builds its prompt and schema with the app's own functions;
  `build_dataset.py` looks every gold enum up by the phrase the generator dictates
  (`Ontology.term`), and `score.py` takes the scored fields, the FNA lymph impressions, the rule
  set and the constraints from the ontology. `PROMPT_VERSION` hashes the prompt and schema, and
  each version writes its own prediction file, so runs on different knowledge are never mixed.
- **Constraints ↔ checks ↔ benchmark.** A constraint is a physician-facing check
  (`validation.py`) and a benchmark metric (`constraint_ok`: share of predicted nodules that
  break no constraint the gold nodule does not also break).

## What stays in code

Grammar, not vocabulary: where a nodule starts, how numbers and sizes are read, sections
(conclusion, comparison), lymph-node sides, and the report sentence structure. Those live in
`lexicon.py`, `extraction.py` and `render.py`.

## Editing

1. Change `data/forms/tirads-acr-2017/ontology.yaml` (values in English, physician text in Vietnamese; cite the
   ACR source of any new constraint in `source`).
2. `make ontology` to refresh the generated files.
3. `make check`. A new `say` phrase that the normalizer does not read fails the test: add a
   pattern or an ASR variant to the same value.
4. A change to the prompt or schema creates a new benchmark `PROMPT_VERSION`; rerun the models
   you compare and attach the before/after table (CONVENTIONS §7).

## Loading the graph into Neo4j

```bash
cypher-shell -u neo4j -p <password> -f data/forms/tirads-acr-2017/generated/tirads.cypher
```

Then, for example, all values a constraint forbids for spongiform nodules:

```cypher
MATCH (c:Constraint)-[:WHEN]->(:Value {id: "nodule.composition=spongiform"}),
      (c)-[:FORBIDS]->(v:Value)
RETURN c.id, v.label;
```
