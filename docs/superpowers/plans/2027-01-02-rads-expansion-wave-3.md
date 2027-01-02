# RADS expansion, wave 3: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (inline). Steps use checkboxes.

**Goal:** PI-RADS, O-RADS, LI-RADS and BI-RADS run from dictation to the printed report with the fake LLM, each with
templates a physician can edit, its screen and its evaluation cases. All stay drafts that no deployment offers.

**Architecture:** each system joins its pack and decision table to `PackSystem` in one class and one registry line;
the rest is data (prompt, few-shots, templates, cases) and a `system.js`. BI-RADS has no decision table, so its
code only checks.

**Tech stack:** Python 3.11, Pydantic 2, FastAPI, pytest; React, `node --test`, Playwright.

**Spec:** [2027-01-01-rads-expansion-design.md](../specs/2027-01-01-rads-expansion-design.md).

## Global constraints

Those of [wave 1](2027-01-01-rads-expansion-wave-1.md): about 400 changed lines, never above 800; TI-RADS and
Lung-RADS golden files, prompts and responses unchanged; packs are `0.1-draft`; no ACR text, image or PDF; no
`patterns`; physician-facing text in Vietnamese. In addition:

- No paid LLM run (D3) and no golden report before a physician has read the form.
- BI-RADS is in no `V2R_FORMS`, demo included, until the ACR has answered (D2).
- Dictation in few-shots and cases is synthetic, and no few-shot repeats a case.

## Start

Tasks 2 and 3 (BI-RADS packs) start from `develop`. Everything else needs the system class, the tables, the screens
and the scorer, which were on separate branches when the owner asked not to wait (2027-01-02). They are merged in the
branch `stack/rads-wave-2`, the base of task 1, so that each diff shows its own change only. Once wave 2 is in
`develop`, the base of task 1 becomes `develop` and the helper branch goes.

## Pull requests

| Task | Branch | Base | Content |
| --- | --- | --- | --- |
| 1 | `feat/pack-stated-category` | develop | What the kit lacks for a category only the physician gives; tests over every form |
| 2 | `data/birads-us-pack` | develop | BI-RADS v2025 ultrasound pack |
| 3 | `data/birads-mg-pack` | 2 | BI-RADS v2025 mammography pack |
| 4 | `feat/pirads-form` | 1 | PI-RADS class, prompt, few-shots, templates, registry line |
| 5 | `feat/pirads-ui` | 4 | PI-RADS listing and screen, one browser test, guide |
| 6 | `test/pirads-cases` | 4 | 30 synthetic PI-RADS cases |
| 7–9 | `feat/orads-form`, `feat/orads-ui`, `test/orads-cases` | 1, 7, 7 | The same for O-RADS |
| 10–12 | `feat/lirads-form`, `feat/lirads-ui`, `test/lirads-cases` | 1, 10, 10 | The same for LI-RADS |
| 13 | `feat/birads-form` | 1, with 2 and 3 in `develop` | Checks, class and both forms |
| 14–15 | `feat/birads-ui`, `test/birads-cases` | 13 | Listing with an order name per form; 15 cases per form |

Order: 1, then 4–6, 7–9, 10–12, 13–15. Tasks 2 and 3 fit in anywhere before 13. The systems do not depend on each
other, so a late review of one does not stop the next. Cases are a PR of their own because a radiologist reads them
and a developer reads the rest. If task 13 passes 800 lines, mammography becomes its own PR.

## Found while planning: what the kit lacks

Rows 1 to 4 were read in the code of wave 2. Row 5 was seen when the BI-RADS packs were printed with it:

| # | Today | Needed |
| --- | --- | --- |
| 1 | With nothing computed, a category the physician dictated prints as a blank to fill until it is confirmed | It prints as a suggestion, and signing waits for its confirmation. Needed by BI-RADS, and by PI-RADS when only the overall category is read (pack question Q3) |
| 2 | A lesion without a category prints "không xếp mức", and the screen says so too | Nothing, when the form has no category per lesion (BI-RADS) |
| 3 | The "no deployment lists it" test over tracked files names `lungrads-2026` only | Every draft pack except `lungrads-2022` |
| 4 | The contract test knows one later system, by name | Every system that answers with `result` |
| 5 | **A lesion in the right breast still leaves the default sentence "Tuyến vú phải không thấy khối".** The same holds for an ovary, and for a prostate zone | A section says which lesions lie in it. With one there, its normal sentence is not printed |

## Interfaces

Consumed, as merged in wave 2:

```python
pirads.assess(values, ids, rules_version: str, volume_factor: float)
orads.assess(values, ids, rules_version: str, limits: Limits, management_texts: Mapping[str, str], age=None)
lirads.assess(values, ids, exam_date: date, rules: Rules, age=None)
ScoreInput: values, ids, exam_date, age
PackSystem: name, notice_texts, prompt_version = "v1"; __init__(forms_dir, form_id); score(ScoreInput)
```

Produced:

```python
# services/rads/{pirads,orads,lirads,birads}.py — what they read of self.raw is read once, in __init__
class PiRadsSystem(PackSystem); class ORadsSystem(PackSystem); class LiRadsSystem(PackSystem)
class BiRadsSystem(PackSystem)          # both forms
# domain/birads/checks.py
def assess(values: Mapping[str, FieldValue], ids: Sequence[int], rules_version: str) -> tuple[dict[int, LesionResult], ExamResult]
```

Template ids are `<system>-normal` and `<system>-lesion`; for BI-RADS `birads-us-…` and `birads-mg-…`.

## Review focus

1. "T2 4 điểm, DWI 3 điểm": two scores of one lesion, never a TI-RADS level or a PI-RADS category.
2. "Không tiêm thuốc" is DCE "x", not a missing score; "không thấy bắt thuốc" is a negative DCE.
3. A size in centimetres ("khối 3,2 cm", "3 phân 2") is stored in mm; kept as 3.2 it is reminded.
4. A finding on one side never fills the other: "buồng trứng trái bình thường, bên phải có nang", "vú trái BI-RADS 2, vú phải 4A".
5. A physician who reads only the final category gets it printed after confirming it, and nothing computed beside it.

Lines 1–4 are a few-shot and a case in the task of the system they name (3 in every system); line 5 is a test of task 1.

## Tasks

Each: failing test, run it, code, run it, all of `make check` and the UI tests in parallel parts, commit, PR.

### Task 1: the category only a physician gives

Files: `domain/common/{pack_report,pack_checks,pack_result}.py`, `messages/pack.py`, `ui/src/rads/pack/bar.js`,
`tests/contract/test_rads_contract.py`, `tests/unit/forms/test_form_packs.py`; create `tests/unit/forms/test_pack_forms.py`.

- [ ] `test_a_dictated_category_prints_as_a_suggestion`: on the fake system made to compute nothing, `impression.category`
  suggested "2" prints "FAKE-RADS 2" with status `suggested`. `ExamResult.category` stays null.
- [ ] `test_it_must_be_confirmed_before_signing`: the same report has the error `CATEGORY_NOT_CONFIRMED`, for the exam or a
  lesion; confirming clears it, prints the category as confirmed and gives `category_source` "physician".
- [ ] `test_a_form_without_a_category_per_lesion_says_nothing_of_it`: without `nodule.physician_category` in the pack no
  lesion line holds "không xếp mức"; `packLesion` returns null.
- [ ] `test_a_lesion_takes_away_the_normal_sentence_of_its_place`, over every pack: a section of the `report` block may have
  `lesions: {nodule.side: [right]}`. While a lesion matches, the section prints what was said of it and otherwise "Xem tổn
  thương 1.", never its normal sentence, whether that is a default, reworded or switched off. If the physician said
  "normal" there, `NORMAL_WITH_LESION` reminds and does not block signing (owner, 2027-01-02). A lesion without a side or zone takes the default
  sentence from every section that could hold it. The packs of BI-RADS, O-RADS and PI-RADS get the key. LI-RADS does not: a liver of normal shape may hold
  an observation, so its normal sentence no longer speaks of the parenchyma.
- [ ] `test_no_deployment_offers_a_draft`: every pack whose version ends in `-draft`, except `lungrads-2022`, is in no
  tracked `V2R_FORMS` and not in the default settings.
- [ ] Contract: `Sample` gets `lesion_category`; the check on `result` runs for every form that is not TI-RADS or Lung-RADS.
- [ ] `test_pack_forms.py`, over every pack with a `report` block and a `prompts` folder: no `{{` is left in the prompt;
  every few-shot gold passes the answer schema; each few-shot quote is in its input; the two template kinds exist and
  load. `test_no_few_shot_repeats_a_case` compares inputs with `eval/packs/data/`.

### Tasks 2 and 3: BI-RADS packs

Files: `data/forms/birads-us-2025/{pack,ontology}.yaml`, `data/forms/birads-mg-2025/{pack,ontology}.yaml`, a test each
beside `test_pirads_pack.py`.

- [ ] Read the ACR's public v2025 "What's New" and summary forms, as page images. A term they do not show is an
  `open_questions` entry, never filled from the 2013 edition.
- [ ] Categories 0, 1, 2, 3, 4, 4A, 4B, 4C, 5, 6 with management from the spec. "4" exists so that "BI-RADS 4" is not lost.
  Category 0 has one text for both cases (more imaging, or earlier images for comparison).
- [ ] `breast_right.category` and `breast_left.category` list the codes of `assessment.categories` themselves, so that the
  report says "BI-RADS 4A" and not only the label; a test keeps the two lists equal. There is no
  `nodule.physician_category` and no rule row: the standard has no table.
- [ ] Fields are those of the spec, with side, clock position and distance from the nipple in mm. In mammography the
  words v2025 dropped are in the description of the field that replaces them, for the prompt.
- [ ] The ultrasound summary form does not divide category 4 (p. 492); the mammography form does (p. 176). Both packs take
  4A to 4C, and ultrasound asks the department.
- [ ] Open questions B-1, B-2, B-3 and the template. Tests: no field value from the 2013-only list ("popcorn",
  "dystrophic", "punctate", "milk of calcium", "microlobulated" in mammography); the pack passes the tests of every pack.

### Tasks 4, 7, 10: the form of PI-RADS, O-RADS, LI-RADS

Files: `services/rads/<system>.py`, one line in `registry.FACTORIES`, `data/forms/<form>/prompts/extraction/v1/*`,
`data/forms/<form>/templates/{normal,lesion}.json`, a `Sample` in the contract test, `tests/unit/services/test_<system>.py`.

- [ ] Class and registry line; the contract test fails without the `Sample`, then passes from dictation to signing.
- [ ] Prompt: the general rules of Lung-RADS v2 (only what is said, last correction wins, quotes copied, denial over a
  whole list, no category computed), then the system's own rules below. Four few-shots: normal exam; one lesion; two
  lesions with a denial; centimetres with a correction.
- [ ] Templates: every section of the pack in its order, technique from `technique_default`.

| System | Prompt rules of its own | Tests of its own |
| --- | --- | --- |
| PI-RADS | "điểm 4" after T2, DWI or ADC is that sequence's score; "PI-RADS 4" is the physician's category; no contrast → DCE "x" for every lesion; three axes | DWI 3 with DCE positive in the peripheral zone → 4 through the API; PSA density only with PSA and volume; earlier treatment → not applicable, no category printed |
| O-RADS | Colour score 1–4 is not the category; each ovary in its own field; the largest diameter first | The management follows menopause; age is used only when menopause is uncertain or the uterus absent, and is said to be derived; "không thấy buồng trứng trái" is not category 0 |
| LI-RADS | Rim or nonrim enhancement is asked apart; washout only when nonperipheral; earlier size and date | No risk factor → not applicable with the reason; no exam category is printed; the case list shows the observation of most concern; an ancillary feature changes nothing until it is accepted |

### Tasks 5, 8, 11: the screen

Files: `ui/src/rads/<system>/system.js`, `ui/src/rads/{index,panels,planned}.js(x)`, `ui/e2e/{lines.json,sections.e2e.js,app.js}`,
`docs/{handover,domain-glossary,adding-a-rads-system}.md`.

- [ ] `system.js` is `packSystem({...})` with names, form, order name, example and `tones`; the system's entry leaves
  `planned.js`, and `panelsOf` gives it the pack's panels. LI-RADS tones: LR-NC 0, LR-1 to LR-5 by their number, LR-M and LR-TIV 5.
- [ ] `index.test.js`: a history row with category "4" is coloured and named by its own form for all systems with a 4.
- [ ] Browser test: the system's dictation, a category clicked, a section edited by hand and put back, the printed page.
  Then look at the screen once at desktop and phone width, and put the pictures in the PR.

### Tasks 6, 9, 12: evaluation cases

Files: `eval/packs/data/<form>.jsonl`, one test that runs `pack_run.check` over each file.

- [ ] 30 cases: 10 `dev`, 20 `test`. Together they give every category and, in each split, a denial, two lesions, a
  correction, centimetres and a missing input. `why` cites the page and is worked out by hand before the app is run.
- [ ] `pack_run.py --form <form>` finds nothing wrong. Where it does, the page decides, not the code; a fault in a table is
  fixed in a PR of its own.

### Task 13: the forms of BI-RADS

Files: `domain/birads/{__init__,checks}.py`, `messages/birads.py`, `services/rads/birads.py`, two registry lines, prompts,
few-shots and templates of both forms, two `Sample`s, tests.

- [ ] `assess` never sets `computed_category` or a lesion category. Without `impression.category` the exam is not complete and
  that path is missing.
- [ ] Notices, a test each: `CATEGORY_1_WITH_FINDING`, `FOUR_WITHOUT_LETTER` (mammography only, until Q4 of the ultrasound
  pack is answered), `BREAST_ABOVE_EXAM` (a breast 1–5 above an exam
  1–5). A 0 or 6 on either side is not compared (question B-3).
- [ ] Speech engine: the pack has more phrases than the 100 it takes, and the last ones are cut. The order of the fields
  or the list decides which; a test names the phrases that must be in.
- [ ] Prompt: a category said of one breast goes to that breast, one of the exam to `impression.category`; an old term takes
  the value the field description gives, with the physician's own words as quote.

### Tasks 14 and 15: screen and cases of BI-RADS

- [ ] As tasks 5 and 6, both forms in one `system.js`: `orders` gives "Siêu âm tuyến vú" and "Chụp nhũ ảnh". The listing says
  v2025, not "Atlas 2013", and no longer names MRI. It stays "in development".
- [ ] 15 cases per form, 5 of them `dev`. `expect.category` is null, because nothing is computed; the dictated category
  is in `gold`.

## Coverage of the spec

| Spec | Task |
| --- | --- |
| Step c and d of PI-RADS, O-RADS, LI-RADS | 4–12 |
| BI-RADS packs, checks, screen | 2, 3, 13–15 |
| Order name per form (G7), history row (G6), used for real | 14, and 5, 8, 11 |
| Drafts offered nowhere | 1 |
| Reading measured on a real model | Not here: needs a new decision on cost (D3) |
| Golden reports | Not here: after a physician has read each form (D4) |
| Words the speech engine does not know | The cloud engine gets each pack's phrases; the local one is not in this wave |

## Needed from others

None of this stops the code. Without it nothing can be offered to physicians.

- Owner: the ACR's answer (D2), a reviewing radiologist per system (D4), and a cost limit when reading is to be measured.
- Physicians: the questions in the spec and in `open_questions` of each pack.
