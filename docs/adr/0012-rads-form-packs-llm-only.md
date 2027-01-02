# 12. Each RADS system is a form pack, and new systems are read by the LLM only

Date: 2026-12-08

## Status

Accepted (project owner, 2026-12-08); amended 2026-12-09. Extends ADR 0004 from one ontology to
one per RADS system, and applies ADR 0011 §6 to the new systems. Amended by [ADR 0017](0017-one-shared-kit-for-new-rads-systems.md) (2027-01-01):
new systems no longer wait for a department template. Replaces the "three modules"
proposal (`docs/migration-three-modules.md`), which PR #90 removed before it was merged.

Amendment (project owner, 2026-12-09):

- Lung-RADS is no longer on hold (ADR 0011 §6): the core work builds its pack, engine, prompt and
  UI. PI-RADS stays on hold until the department supplies a complete report template.
- PR #90's Lung-RADS ontology is accepted as written, rule ids included. The engine follows its
  field names, value names and rule ids, not the other way round (point 4).

## Context

The app reports one study type: thyroid ultrasound, scored with ACR TI-RADS 2017. About 60 % of
the backend logic is thyroid-specific (field paths, dictation grammar, nodule pairing, rendering,
UI rows). The owner decided to add Lung-RADS (low-dose chest CT screening) first. PI-RADS
(bpMRI) follows once the department supplies a complete report template.

Two designs were drafted in parallel on 2026-12-08:

| | Form pack | Three modules (PR #90) |
| --- | --- | --- |
| Where a system lives | One folder `data/forms/<form_id>/` with everything the system brings, and one version for all of it | `data/ontology/<module>.yaml`, `prompts/extraction/<module>/`, `data/templates/<module>/`, `domain/modules/<module>/` |
| Report | `form_id` + `form_version` in the JSON body, no migration | `module` column, migration 0005 |
| Reading the dictation | Not decided | A dictation grammar per module |
| Category rules | Not decided | A generic decision-table engine driven by YAML |
| State | Code started: loader, form id on reports, `section` template block, TI-RADS golden test (157 cases, byte-identical) | Draft `lungrads.yaml` (75 fields, Vietnamese wording from the department forms, 36 rules, 14 open questions) and the plan |

Two facts settle the open points:

- **ADR 0011.** With a strong SLM, the rule extraction adds no accuracy (0–0.7 points, inside
  every CI), and new systems are to be API-only.
- **A Lung-RADS v2022 scoring engine was written on 2026-12-08**, before this ADR, in
  `backend/app/domain/lungrads/` on the branch `feat/lungrads-rules`. That branch was local
  when this ADR was opened; it goes to review in its own PR, not in this one. On 2026-12-08 the
  engine had 106 tests, among them 21 rows of the review spec that
  were checked by hand against the RAD at Hand v2022 calculator (about 40 entries, no
  difference). Its thresholds were Python constants. PR #90 encodes the same
  numbers in YAML: sizes, growth > 1.5 mm or > 2 mm³ in 12 months, USPSTF, and aorta and
  pulmonary artery levels.

## Decision

1. **A RADS system is a form pack.**
   - Each standard version gets one folder, `data/forms/<form_id>/`, for example
     `tirads-acr-2017` or `lungrads-2022`. The folder holds `pack.yaml` (id, version, title,
     classification, standard, modality, locale) and `ontology.yaml`. Prompts, templates, `asr.yaml` and
     eval cases join it later.
   - `V2R_FORMS` lists the forms a deployment offers, the first being the default, and
     `V2R_FORMS_DIR` names the root folder. A missing or invalid pack stops the start.
   - Every report stores `form_id` and `form_version` in its JSON body. Rows from before read
     `tirads-acr-2017` / `1.0`. There is no `module` column and no migration.
   - A new standard version is a new form id, so a report keeps the version it was made with.
   - TI-RADS moves into its pack step by step. `data/ontology/tirads.yaml` stays where it is
     until then. Each step keeps the TI-RADS output byte-identical (golden test).
2. **New systems are read by ASR + LLM only.**
   - Lung-RADS, PI-RADS and later systems get no dictation grammar, no regex patterns and no
     rule extraction.
   - Their ontology keeps `say` phrases and ASR variants for hotwords and the prompt, but no
     `patterns`.
   - If the LLM is off or fails, the draft of such a report has no values, and the physician
     fills the fields by hand.
   - TI-RADS keeps its rules as ADR 0011 describes.
3. **Rule tables: the numbers in YAML, the logic in Python.**
   - The pack ontology holds the table as reviewed, with a source on each row:
     - categories, management text and recommendations;
     - named size thresholds (mm and mm³) and the growth definition;
     - eligibility and measurement levels;
     - one row per rule, with the ontology's own rule ids (for Lung-RADS `E0-*`, `N2-*`,
       `A4A-*`, `C3-*`, `X-4X`, ...).
   - Python in `backend/app/domain/<system>/` (pure, no I/O) reads those numbers once at start.
     Python also does what a table does not express well: stepped management, growth across
     exams, the exam category from its nodules, the 4X and S suggestions, and conflicts.
   - A test builds inputs on both sides of every size boundary of every rule row and checks the
     engine's category. The test fails on a row the engine does not implement, and on an engine
     rule with no row.
   - No generic decision-table engine is built.
   - Categories and recommendations stay deterministic (ADR 0011 §5), and every assessment
     records the `rules_version` that produced it.
4. **The Lung-RADS pack is `data/forms/lungrads-2022/`** (PR #90, merged): `pack.yaml` and an
   `ontology.yaml` with no `patterns` and a named `thresholds` block. It is the source of the
   Lung-RADS fields, values and rule ids (amended 2026-12-09):
   - The engine in `backend/app/domain/lungrads/` takes the ontology's field names, value names
     and rule ids; the ontology is not renamed to fit the engine. The rule ids of the earlier
     review spec (`L-*`) are dropped.
   - Where the review spec or the engine covers a case the ontology does not, it becomes a
     proposal for the ontology (`docs/forms/lungrads/`), reviewed by the physicians before the
     pack's author adds it. Until then the engine marks such a rule as awaiting review.
   - The spec's open questions are merged into the ontology's `open_questions`, one list for
     the physicians.

   The engine loads its numbers from that file. A patient
   with known lung cancer is not screening, so the report gets no Lung-RADS category (ACR
   note 16).
5. **Work split.**
   - The pack's knowledge (fields, Vietnamese wording, table rows, open questions) belongs to its
     author. For Lung-RADS that is the author of PR #90, with the physicians' review.
   - The form-pack core, the engines and the LLM wiring belong to the core work.
6. **Points taken from PR #90 into the form-pack plan:**
   - a test that keeps thyroid-specific literals (`gland.*`, `lymph.<side>`, `TR1`–`TR5`) inside
     the TI-RADS pack and domain code;
   - a `?form=` filter on `/reports`, `/templates` and `/field-definitions`, with an index when
     the case list needs one;
   - a time study at the department as a Lung pilot KPI: total time per case, typing time and
     switches between image and report, since physicians there type their own reports;
   - these risks:
     - mean diameters and solid components are critical numbers, so ASR number errors are
       measured before any pilot;
     - long reports may need the prompt split by section.

## Consequences

- PR #90 is merged as the Lung-RADS pack; `docs/migration-three-modules.md` is gone.
- `feat/lungrads-rules` renames the engine's fields, values and rule ids to the ontology's,
  replaces the constants in `rules.py` with values read from the pack, and adds the cross-check
  test. Engine rules with no ontology row wait for the physicians' review (point 4).
- Adding a system means a pack folder, a `domain/<system>/` engine and a prompt. Neither the
  database schema nor the `v1` TI-RADS contract changes. The extraction contract for other
  systems (`v2`) is decided when the first such pack is wired to the API.
- The new systems inherit ADR 0011's privacy terms: the audio and transcript go to the speech
  and LLM APIs. A hospital deployment needs the hospital's agreement, and with no local
  extraction there is no offline draft.
- The physicians get one list of open questions per pack, kept in its `ontology.yaml`.

## Amendment 2026-12-26: a denied finding is left empty

Project owner, 2026-12-26. An abnormal Lung-RADS value whose own quote denies it is left out of the draft; the
reminder `LUNGRADS_NEGATED_QUOTE` stays until the physician decides the field. Before, it only warned and the value
was confirmed at Hoàn tất. Point 2 holds: the check reads the LLM's quote, never the dictation, and fills nothing.
