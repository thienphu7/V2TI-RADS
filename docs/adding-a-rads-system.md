# Adding a RADS system

A system is a form pack, a domain package, one class and a UI folder. The rules behind this:
[ADR 0012](adr/0012-rads-form-packs-llm-only.md) and
[ADR 0014](adr/0014-rads-systems-behind-one-interface.md).

- **Read by ASR and LLM only.** No dictation grammar and no regex rules.
- **The LLM extracts, code decides.** Category and recommendation come from deterministic code.
- **Numbers and wording come from the department and the standard**, with the source written next to
  them. If you have no source, add it to `open_questions` of the pack and ask a physician.

`backend/tests/contract/fake_rads.py` is the smallest complete system and
`backend/tests/fixtures/forms/fake-rads-1/` its pack. Lung-RADS is the real example. The steps below
use PI-RADS v2.1 as the name only; nothing of it exists yet.

## Before writing code

- [ ] The department's report template and at least a few sample reports
- [ ] The published standard, its version, and who reviews the medical content
- [ ] One category per exam or a level per lesion?
- [ ] Synthetic dictations with their expected values, for the tests and the evaluation

## 1. Form pack

`data/forms/pirads-2-1/`. The folder name is the `form_id` stored in every report: lower case,
digits and hyphens, one id per version of the standard, **never renamed**.

| File | Holds |
| --- | --- |
| `pack.yaml` | Id, version, title, classification, standard, modality. A `-draft` version can be signed only with `V2R_ENV=dev` or in the online demo |
| `ontology.yaml` | Fields, values, Vietnamese labels, thresholds, categories, rule rows with their source, `open_questions` |
| `prompts/extraction/v1/system.template.md` | The prompt; `{{exam_fields}}`, `{{nodule_fields}}` and the others are filled from the ontology |
| `prompts/extraction/v1/few_shots.jsonl` | Synthetic examples `{"input", "gold"}` |
| `templates/*.json` | At least one normal template and one with a lesion |

`app/forms/ontology.py` reads the pack and `app/forms/extraction.py` builds the prompt and the
answer schema. Neither needs a change.

## 2. Domain

`backend/app/domain/pirads/`, pure Python, no I/O, no import from another system:

- scoring that reads its numbers from the pack;
- checks that return an `Issue` with a stable code;
- the report text.

Text for the physician goes in `backend/app/messages/pirads.py`. A renderer that composes Vietnamese
sentences is added to `ALLOWED` in `backend/tests/unit/test_messages_location.py`.

Test every size boundary on both sides, and check that each rule row of the pack is implemented.

## 3. The class

`backend/app/services/rads/pirads.py` implements `RadsSystem` (`services/rads/base.py`, documented
method by method). For a new system:

- `answer = AnswerSlot(YourModel)`: the default key `answer` stores any JSON;
- `template_copy_key = "template_snapshot"`, with `ReportTemplate` templates;
- `assess` returns its result under the key `result`;
- `keyterms` returns `pack_keyterms(self.ontology)`, the words the cloud speech engine is told to expect;
- `LlmReader(...)` keeps `level_shorthand=False`, so "T4" reaches the LLM as said, and `years=True`, so "ba mươi năm"
  is 30 years, not 35.

These need no schema change and no migration. Do not add new keys like `lungrads` to
`schemas/reports.py`; those exist for reports saved before this structure.

## 4. Register it

One line in `FACTORIES` of `backend/app/services/rads/registry.py`:

```python
"pirads-2-1": lambda c: PiRadsSystem.load(c.forms_root),
```

This is the only shared file of the backend that changes. The form is offered once `V2R_FORMS`
lists it.

### A new version of a system

A new version of the standard is a new form, not a new system
([ADR 0015](adr/0015-two-lung-rads-versions-side-by-side.md)): its own pack, the same domain package and
class, one more line in `FACTORIES` and one more id in `forms` and `versions` of `system.js`. In the
domain only what the standard changed gets a module per version. Never edit the pack of the old version
to match the new one: saved reports are read with it.

## 5. UI

- `ui/src/rads/pirads/system.js`: names, `forms`, order name, level colours, `lesionLevel`;
- `ui/src/rads/pirads/panels.jsx`: what it draws in the findings column (all parts optional);
- one line in `RADS_SYSTEMS` of `ui/src/rads/index.js` (take the listing out of `planned.js`) and one
  in `ui/src/rads/panels.jsx`.

Fields, options and sections need no UI code: they come from `GET /field-definitions`.

**Known gap.** `GET /reports/{id}` does not return the `result` of a new system: only TI-RADS levels
and the `lungrads` object are in the `v1` contract. The case list does show the category. A bar like
the Lung-RADS one needs an optional `result` field in `ReportRead`, set in
`services/reports/derivation.py`. That is an additive change; make it with the first system that
needs it, and describe it in [api.md](api.md).

## 6. Tests

| Test | What to do |
| --- | --- |
| `backend/tests/contract/test_rads_contract.py` | Add a `Sample`. It fails until every registered system has one, then takes the system from dictation to signing |
| `backend/tests/unit/test_boundaries.py` | Add the folder name to `test_the_systems_are_the_folders_of_the_domain`; the import rules then apply by themselves |
| `ui/src/rads/index.test.js` | Runs over every system in the list |
| Golden reports | One per kind of report, reviewed by a physician before it is committed |

## 7. Before physicians use it

- [ ] Every `open_questions` entry that blocks a field or rule is answered
- [ ] An evaluation on synthetic dictation, with its result in `eval/results/`.
  `eval/slm` scores TI-RADS and `eval/lungrads` Lung-RADS, so a scorer for the new form is part of the work
- [ ] Speech recognition of the new words. The cloud engine gets the form's own (`keyterms`); the local
  engines (Nhanh) still get the TI-RADS ones for every form (`adapters/asr/biasing.py`)
- [ ] The pack version is no longer a draft
