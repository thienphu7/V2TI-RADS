# Adding a RADS system

A system is a form pack, a domain package, one class and a UI folder. The rules behind this:
[ADR 0012](adr/0012-rads-form-packs-llm-only.md),
[ADR 0014](adr/0014-rads-systems-behind-one-interface.md) and
[ADR 0017](adr/0017-one-shared-kit-for-new-rads-systems.md).

- **Read by ASR and LLM only.** No dictation grammar and no regex rules.
- **The LLM extracts, code decides.** Category and recommendation come from deterministic code.
- **Numbers and wording come from the department and the standard**, with the source written next to
  them. If you have no source, add it to `open_questions` of the pack and ask a physician.

`backend/tests/contract/fake_rads.py` is the smallest complete system and
`backend/tests/fixtures/forms/fake-rads-1/` its pack. The steps below
use PI-RADS v2.1, a complete system made from its pack, as the example.

## Before writing code

- [ ] The department's report template and sample reports, if there are any. Without them the `report` block of the
  pack follows the standard, and is the one place to change later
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
| `ontology.yaml`, block `report` | The printed report: organ sections with their normal sentence, lesion lines, technique, conclusion. Every field needs a place, or the start stops. A section about one side or zone says which lesions lie in it (`lesions: {nodule.side: [right]}`) |
| `ontology.yaml`, `speech_first` (optional) | The cloud speech engine takes 100 phrases. A pack with more names the fields that must not be cut |
| `prompts/extraction/v1/system.template.md` | The prompt; `{{exam_fields}}`, `{{nodule_fields}}` and the others are filled from the ontology: values, `say` and `prompt.notes`. A `description` is for people and never reaches the model |
| `prompts/extraction/v1/few_shots.jsonl` | Synthetic examples `{"input", "gold"}` |
| `templates/*.json` | At least one normal template and one with a lesion |

`app/forms/ontology.py` reads the pack and `app/forms/extraction.py` builds the prompt and the
answer schema. Neither needs a change.

## 2. Domain

`backend/app/domain/pirads/`, pure Python, no I/O, no import from another system: one function that reads the
effective values and returns a `LesionResult` for each lesion and an `ExamResult` (`schemas/rads_result.py`). It
says what is missing instead of guessing, and reads its numbers from the pack.

Texts of its `notices` go in `backend/app/messages/pirads.py`. Test every size boundary on both sides, and check
that each rule row of the pack is implemented.

## 3. The class

`backend/app/services/rads/pirads.py`, a subclass of `PackSystem` (`services/rads/pack_system.py`):

```python
class PiRadsSystem(PackSystem):
    name = "PI-RADS"
    notice_texts = NOTICE_TEXTS

    def score(self, case: ScoreInput) -> tuple[dict[int, LesionResult], ExamResult]:
        """The category of each lesion and of the exam."""
```

`PackSystem` brings the rest from the pack: AI reading, report, reminders, templates and the findings column. What it
guarantees, by test over every pack:

- a category the physician read that differs from the computed one, or has none to compare with, blocks signing until
  it is confirmed; the confirmed one is printed;
- a lesion takes away the normal sentence of its place, and a place said to be normal with a lesion in it is a
  reminder; an organ the exam left out or that was removed (`not_examined`) gets no normal sentence;
- a default sentence gives way to a question where something said elsewhere speaks against it (`no_default`: a tumour in
  vein and "the portal vein is patent");
- an abnormal value never comes with the normal sentence of its section, and a value the report does not say is a
  reminder;
- a dictated technique that contradicts `technique_default` (`technique_instead`) is printed in its place; a technique
  the department wrote is kept;
- a physician's template must keep every section and the lesions.

Do not add new keys like `lungrads` to `schemas/reports.py`; those exist for reports saved before this structure.

## 4. Register it

One line in `FACTORIES` of `backend/app/services/rads/registry.py`:

```python
"pirads-2-1": lambda c: PiRadsSystem(c.forms_root, "pirads-2-1"),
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

- `ui/src/rads/pirads/system.js`: `packSystem({...})` with names, `forms`, order name (`orders` where the
  forms of a system differ) and a colour for every category;
- one line in `RADS_SYSTEMS` of `ui/src/rads/index.js` and one in `ui/src/rads/panels.jsx`, which gives it
  the panels of `ui/src/rads/pack`. The landing page shows it as "in development" until the server offers it;
- a case in `ui/e2e/packs.e2e.js`, which takes it from dictation to the printed page.

Fields, options and sections need no UI code: they come from `GET /field-definitions`.

The category bar reads `result` of `GET /reports/{id}` and `nodules[i].result`
([api.md](api.md#reports-of-later-systems)).

## 6. Tests

| Test | What to do |
| --- | --- |
| `backend/tests/contract/test_rads_contract.py` | Add a `Sample`, and a row in `test_template_formatting.py`. It fails until every registered system has one, then takes the system from dictation to signing |
| `backend/tests/unit/test_boundaries.py` | Add the folder name to `test_the_systems_are_the_folders_of_the_domain`; the import rules then apply by themselves |
| `ui/src/rads/index.test.js` | Runs over every system in the list |
| Golden reports | One per kind of report, reviewed by a physician before it is committed |

## 7. Before physicians use it

- [ ] Every `open_questions` entry that blocks a field or rule is answered
- [ ] An evaluation on synthetic dictation, with its result in `eval/results/`.
  [`eval/packs`](../eval/packs/README.md) scores every form made from a pack: the new form needs cases, no scorer
- [ ] Speech recognition of the new words. The cloud engine gets the form's own (`keyterms`); the local
  engines (Nhanh) still get the TI-RADS ones for every form (`adapters/asr/biasing.py`)
- [ ] The pack version is no longer a draft
