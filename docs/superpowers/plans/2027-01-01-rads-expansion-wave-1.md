# RADS expansion, wave 1: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (inline). Steps use checkboxes.

**Goal:** the five pull requests that need nothing else first: shared LLM answer (K1), exam result in the API
(K4), and the data packs of PI-RADS, O-RADS and LI-RADS (step a of each).

**Architecture:** K1 moves the Lung-RADS answer reading and denial check to `domain/common`, with what is
Lung-RADS passed in as a parameter. K4 types the `result` a new system already stores and returns it. The packs
are YAML plus one test that holds over every new pack. None of them changes what a user sees today.

**Tech stack:** Python 3.11, Pydantic 2, FastAPI, PyYAML, pytest.

**Spec:** [2027-01-01-rads-expansion-design.md](../specs/2027-01-01-rads-expansion-design.md), approved 2027-01-01.

Waves 2 (K2, K3, K5, K6, rules of each system) and 3 (forms, UI, BI-RADS) get a plan of their own when this
one is open: their signatures depend on what K1 and the packs look like after review.

## Global constraints

- About 400 changed lines per PR, never above 800. Each of the five starts from `develop`.
- TI-RADS and Lung-RADS golden files, prompts and API responses do not change.
- New packs end in `-draft` and are in no default `V2R_FORMS`.
- No ACR text, image or PDF is committed: term names, thresholds and our own Vietnamese wording, page cited.
- No `patterns`: new systems are read by ASR and LLM only (ADR 0012).
- Code, comments and docs in English; physician-facing text in Vietnamese, in `messages/` or the pack.

## Review focus

1. A Lung-RADS report saved before K1 still loads: `lungrads_extraction` keeps its shape (stored-report test).
2. A signed report of a later system shows the result it was signed with, not a new one (K4 test).
3. TI-RADS and Lung-RADS responses get no new key when there is no result (K4 test and the OpenAPI fixture).
4. A threshold on the wrong side of its limit: each rule row cites its page; step b tests both sides.
5. A word YAML reads as a boolean (`yes`, `no`, `on`): every value key of a pack is a string (pack test).

## Tasks

### Task 1 (K1): `refactor/shared-llm-answer`

Files: create `schemas/form_answer.py`, `domain/common/llm_answer.py`, `domain/common/negation.py`,
`docs/adr/0017-one-shared-kit-for-new-rads-systems.md`; reduce `domain/lungrads/negation.py` to its normal
values; delete `domain/lungrads/extraction.py`; change their importers.

Produces:

```python
# schemas/form_answer.py
class AnswerField: value, quote
class AnswerLesion: quote, fields
class FormAnswer: schema_version: str, fields, nodules      # LungExtraction(FormAnswer) pins "0.1"
# domain/common/llm_answer.py
def read_answer(answer: FormAnswer, segments, registry, label_of, model, digest) -> ExtractionResult
# domain/common/negation.py
@dataclass(frozen=True)
class DenialCheck:
    onto: PackOntology
    normal: Mapping[str, frozenset[FieldValue]]
    def denied(key, value, quote) -> bool
    def denied_part(key, value, quote) -> FieldValue
    def withhold(read: ExtractionResult) -> ExtractionResult
    def issues(held, fields, labels, code: str, text: str) -> list[Issue]
```

- [ ] Point the existing tests at the new names; they fail on import
- [ ] Move the code; add a test that a second pack with its own normal values is checked the same way
- [ ] `make check` parts pass, golden files unchanged; ADR 0017; commit; PR

### Task 2 (K4): `feat/exam-result-api`

Files: create `schemas/rads_result.py`; change `schemas/reports.py`, `services/reports/service.py`,
`tests/contract/`, OpenAPI fixture, `docs/api.md`, `docs/adding-a-rads-system.md`.

Produces `ExamResult` and `LesionResult` as in the spec; `FinalizedView.result`, `ReportRead.result`,
`NoduleView.result` (left out when empty), `PatientStudy.form_id`.

- [ ] Contract test: a fake-form case returns `result.category` as a draft and once signed; TI-RADS has no `result` key; a history row names its form
- [ ] Implement; regenerate the OpenAPI fixture; docs; commit; PR

### Tasks 3–5: `data/pirads-pack`, `data/orads-pack`, `data/lirads-pack`

Files: `data/forms/<form_id>/{pack,ontology}.yaml`, and
`backend/tests/unit/forms/test_<system>_pack.py`. Thresholds and rows are those of the spec.

- [ ] Test first: the pack loads; its version is a draft; categories are those of the standard, in order; every
  field and value a rule names exists; rule ids are unique and each has a source; every value key is a string;
  every value but "other" has a phrase to say
- [ ] Write the pack; commit; PR

The three tests start alike on purpose: the PRs do not wait for each other. K2 replaces the common part with
one test over every pack.
