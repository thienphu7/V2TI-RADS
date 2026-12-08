# Migration plan: one app, three modules (thyroid, lung, prostate)

Status: proposal, 2026-12-08. Needs an ADR (0011) once agreed.

The app today reports one study type: thyroid ultrasound scored with ACR TI-RADS. The goal is
three modules sharing one dictation pipeline:

| Module | Study | Standard | Ontology | State |
| --- | --- | --- | --- | --- |
| `thyroid` | Thyroid ultrasound | ACR TI-RADS 2017 | `data/ontology/tirads.yaml` | In production use |
| `lung` | Low-dose chest CT screening | ACR Lung-RADS v2022 | `data/ontology/lungrads.yaml` | Draft (this plan) |
| `prostate` | Prostate MRI | PI-RADS v2.1 (to confirm) | `data/ontology/pirads.yaml` | Not started: no department template yet |

## 1. What is shared and what is per module

Shared (stays in one place): accounts and voice consent, patients (PID), report lifecycle and
audit events, ASR engines and voice profiles, the SLM adapter, the transcript and
override/confirmation model, the report header, the UI shell.

Per module (one copy each, selected by `report.module`):

| Piece | Thyroid today | Per module after migration |
| --- | --- | --- |
| Knowledge | `data/ontology/tirads.yaml` | `data/ontology/<module>.yaml` |
| Assessment engine | `domain/tirads/{rules,scoring,validation}.py` | `domain/modules/<module>/` behind one `Assessor` interface |
| Dictation grammar | `domain/dictation/lexicon.py` (nodule start "có nhân", lobes, lymph sides) | common grammar (numbers, sizes, sections, negation) + `domain/modules/<module>/grammar.py` |
| Field registry | `domain/findings/fields.py` (`GLAND_FIELDS`, `NODULE_FIELDS`) | built from the module ontology (groups and repeated lesions) |
| Extraction contract | `schemas/extraction.py`, `tirads_extraction.schema.json` | `<module>_extraction.schema.json` + Pydantic mirror per module |
| SLM prompt | `prompts/extraction/v2` | `prompts/extraction/<module>/vN` |
| Report rendering | `domain/report/render.py` | per-module renderer, shared header and section machinery |
| Templates | `data/templates/*.json` | `data/templates/<module>/*.json`, each with `module` |
| ASR biasing / hotwords | thyroid vocabulary | taken from the module ontology's `say` / `patterns` |
| Benchmark | `eval/slm`, `eval/asr` | dataset, gold and scorer per module |

## 2. Ontology format changes (tirads.yaml must keep loading unchanged)

The loader (`backend/app/ontology/model.py`) is shaped for TI-RADS. `lungrads.yaml` uses the
same field/value vocabulary but needs:

1. `module:` key; a registry `get_ontology(module)` (cached per module) replacing the single
   `get_ontology()`; `V2T_ONTOLOGY_PATH` becomes `V2T_ONTOLOGY_DIR`.
2. Full field keys in constraints and inferences (`nodule.attenuation`). Short names stay valid
   for thyroid by defaulting to the `nodule.` prefix, so `tirads.yaml` is not edited.
3. Split `Ontology` into a common core (standard, fields, values, prompt, eval, inferences,
   constraints) and a discriminated `assessment` block:
   - `kind: points` — today's `scoring` (moved, or `scoring` read as an alias).
   - `kind: decision_table` — Lung-RADS: ordered categories with rank, exam rules, lesion rules
     (`when` / `unless` on values, half-open `size` and `solid_component` ranges in mm with
     mm³ equivalents), upgrades (4X), modifiers (S), measurement (mean diameter, growth).
   - PI-RADS will need a third shape (dominant sequence by zone: DWI in the peripheral zone,
     T2W in the transition zone, DCE upgrading PZ 3 → 4). Decide when the template arrives.
4. `values_from` may name `assessment.categories` or another field (lobe lists reused by cysts).
5. Value properties used by lung: `benign` (calcification pattern). Constraint forms:
   `require_any`; flag fields accept `true` / `false` in `when`.
6. Loader checks for decision tables: every rule names known fields and values; categories
   exist; per (attenuation, evolution) the size ranges neither overlap nor leave gaps
   (the draft already passes this check by script: solid baseline 2 | 6 → 3 | 8 → 4A | 15 → 4B,
   matching the ACR table).

`lungrads.yaml` also carries `open_questions` (14 points the physicians must settle, e.g. the
Lung-RADS version printed on the form, baseline vs new, airway nodule level). The loader should
ignore them; a test can fail when a field listed under `blocks` is used by a rule while its
question is still open, if the team wants that guard.

## 3. Data and API changes

- `reports.body` gains `module` (default `"thyroid"`). Migration `0005`: add a `module` column
  (`server_default='thyroid'`, indexed) so the case list can filter; back-fill existing rows.
  Finalized reports keep their frozen template and extraction snapshot, so old reports render
  exactly as before.
- Templates gain `module`; built-in ids become `thyroid/nodule`, `lung/screening`, … with the
  old ids kept as aliases for stored reports.
- API (additive, allowed in `v1` by CONVENTIONS): `module` on `ReportCreate` (default
  `thyroid`), `?module=` on `/field-definitions`, `/templates`, `/reports`. Assessment response
  becomes a union keyed by module (`tirads` | `lung_rads`). Update `docs/api.md`.
- `physician_tirads` stays; lung uses `physician_category`. The rule "the physician-confirmed
  level is printed; a mismatch only warns" applies to every module.

## 4. UI changes

- New case dialog: module picker (default from the user's department or last choice).
- Findings panel is driven by `/field-definitions`, but several thyroid keys are hard-coded
  (`gland.*`, `lymph.left/right`, `TR1..TR5`, lobe handling in `Workspace.jsx`). Replace them
  with group/lesion metadata from the ontology: a lung study is one exam block plus a nodule
  table (#1..#n like the department form) plus "other organs" sections.
- Report panel: per-module preview; Lung-RADS impression shows exam category, S modifier and
  the recommendation checklist.
- Landing and branding (Voice2TI-RADS) are out of scope here.

## 5. Phases

Each phase ends green on `make check` and keeps thyroid behaviour byte-identical (snapshot
tests on rendered reports and assessment output of the existing ACR and handoff cases).

| Phase | Work | Exit criterion |
| --- | --- | --- |
| 0. Decide | ADR 0011 (modules), physicians answer `open_questions` Q1–Q14 for lung, confirm the prostate standard and get a prostate report template | ADR accepted; Q1, Q3, Q5, Q12, Q13 answered (they change rules) |
| 1. Refactor, thyroid only | Ontology registry + core/assessment split; move `domain/tirads` → `domain/modules/thyroid`; `Assessor` interface; common vs module grammar; `module` on reports/templates (migration 0005); API `module` params | All existing tests pass unchanged; thyroid golden snapshots identical |
| 2. Lung knowledge | Load `lungrads.yaml` in CI; decision-table engine with unit tests from the ACR table (one test per rule id, boundary values 3.9/4.0, 5.9/6.0, 7.9/8.0, 14.9/15.0, 29.9/30.0); constraints as physician checks; generated `lung_extraction.schema.json`, prompt, Cypher | Every rule id covered by a test; `make ontology` generates lung artifacts |
| 3. Lung dictation | Lung grammar (nodule start, "Se/Im", long × short axis, solid component, comparison date), ASR hotwords from the ontology, SLM prompt + few-shots from the three department samples; findings UI and renderer; Vietnamese prose report in the order of the department samples | The three department samples dictated end to end produce the sample report (Q14 decides the format) |
| 4. Lung evaluation | Synthetic + real (encrypted, like `eval/real`) lung cases; SLM and ASR benchmarks per module; time study at the imaging department: doctors type while reading, so measure total time per case, typing time and image↔report switches (not the scribe baseline used for thyroid) | Benchmark table in `eval/results/`; pilot with physicians |
| 5. Prostate | Repeat phases 2–4 for PI-RADS once a template exists | — |

Phases 2 and the UI part of 3 can run in parallel after phase 1 lands.

## 6. Risks

- **Version drift.** The department form mixes Lung-RADS "2.0", v1.1 notes and a v2022
  reference; ACR keeps publishing new versions. Keep `standard.rules_version` in every stored
  assessment so a report always says which table produced it.
- **Hard-coded thyroid in UI and grammar.** Phase 1 must find every `gland.` / `nodule.` /
  `TR` literal; a test listing module-specific literals outside `domain/modules/` (like
  `test_messages_location.py`) keeps them out.
- **Lung reports are long and mostly normal.** Most of the value is in defaults ("normal"
  sentences for each organ, as in the department normal template) plus fast nodule entry; the
  SLM prompt grows with 75 fields, so the prompt may need to be split by section.
- **Numbers.** Lung-RADS hinges on one-decimal mean diameters and solid components; ASR number
  errors are critical (`eval: critical`) and must be measured before any pilot.
- **Screening vs follow-up.** Patients with known lung cancer (department sample 1) are not
  screening (ACR note 16); the app must not print a Lung-RADS category for them.
