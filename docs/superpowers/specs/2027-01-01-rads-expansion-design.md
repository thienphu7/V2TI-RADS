# PI-RADS, O-RADS, LI-RADS and BI-RADS on one shared report kit — design

Date: 2027-01-01. Status: **approved by the owner on 2027-01-01**, decisions D1–D3 as proposed. The owner chose the four
systems and "shared kit first" (2027-01-01). Clinical content is a draft until physicians confirm it.

## Intent

Physicians can now customise their TI-RADS and Lung-RADS templates. The other systems the app lists have no
code, because they were waiting for the hospital's report templates. We stop waiting: each system is built now
from the current ACR publication with a standard template, so that a hospital template arriving later is an
edit of data files, not a development project.

| | |
| --- | --- |
| Goals | Four more systems from dictation to printed report; physicians can customise their templates from the first day; one place to fix a report fault; small pull requests that do not wait for each other |
| Non-goals | Other ACR systems (see "Later"); image analysis; rules that read the dictation (ADR 0012); moving TI-RADS or Lung-RADS onto the kit; use on real patients |
| Anti-goals | A computed category the standard does not define; a normal sentence over an abnormal finding; a pack that looks approved before a physician has read it; a rule engine driven by YAML (ADR 0014) |

## Versions

Checked on the ACR site on 2027-01-01. "Latest" is the version the ACR page lists as its current release.

| System | Form id | Standard | Released | Note |
| --- | --- | --- | --- | --- |
| PI-RADS | `pirads-2-1` | [v2.1][pi] | 2019 | No v3 found |
| O-RADS | `orads-us-2022` | [Ultrasound v2022][or] | 2022-11 | MRI is a separate score, later |
| LI-RADS | `lirads-ctmr-2018` | [CT/MRI v2018 Core][li] | 2018 | The CEUS part moved to v2027; CT/MRI diagnosis did not |
| BI-RADS | `birads-us-2025`, `birads-mg-2025` | [v2025 Manual][bi] | 2025-11 | The UI still says "Atlas 2013"; corrected here |

BI-RADS has one lexicon per modality, so ultrasound and mammography are two forms of one system. Its MRI and
contrast mammography lexicons are later.

**Rights.** The ACR documents are "all rights reserved", and this repository is public. The ACR asks software
vendors to license BI-RADS, and has a permission form for its RADS material. Therefore: no ACR PDF, image or
definition is committed; packs hold term names, thresholds and our own Vietnamese wording, with the page cited.
Whether a licence is needed for use is decision D2. This document gives no legal opinion.

[pi]: https://www.acr.org/Clinical-Resources/Clinical-Tools-and-Reference/Reporting-and-Data-Systems/PI-RADS
[or]: https://www.acr.org/Clinical-Resources/Clinical-Tools-and-Reference/Reporting-and-Data-Systems/O-RADS/Ultrasound
[li]: https://www.acr.org/Clinical-Resources/Clinical-Tools-and-Reference/Reporting-and-Data-Systems/LI-RADS
[bi]: https://www.acr.org/Clinical-Resources/Clinical-Tools-and-Reference/Reporting-and-Data-Systems/BI-RADS

## What exists, and what is missing

Ready for a new system: registry, form packs, prompt and answer schema made from the ontology, field registry,
keyterms, `AnswerSlot` with the neutral key `answer`, contract test.

| # | Gap | Where |
| --- | --- | --- |
| G1 | The report is written per system: `domain/lungrads/render.py` has 1,342 lines, with its own template model | `domain/lungrads/` |
| G2 | The `section` block is printed only by the TI-RADS renderer | `domain/tirads/render.py` |
| G3 | Reading the LLM's answer and leaving out denied findings are generic in logic but live in Lung-RADS, with a hard-coded list of normal values | `domain/lungrads/extraction.py`, `negation.py` |
| G4 | `GET /reports/{id}` does not return the result of a new system | `schemas/reports.py` |
| G5 | Sizes have two axes only (`long_mm`, `short_mm`), in the registry and in the LLM schema. Prostate and adnexal lesions need three | `domain/common/registry.py`, `forms/extraction.py` |
| G6 | A patient-history row has no `form_id`; the UI gives its category to the first system that has an exam category. With five such systems a BI-RADS 4A would be shown as Lung-RADS 4A | `ui/src/rads/index.js` (`rowLevel`) |
| G7 | The order name belongs to the system, not the form: ultrasound and mammography would share one | `ui/src/rads/*/system.js` |

## Approaches

| | What | For | Against |
| --- | --- | --- | --- |
| **A. Shared kit, then packs** (chosen by the owner) | Report, template, view and category bar once; a system adds a pack and its decision table | Small PRs; a hospital template is a data edit; one place for safety rules | The last two PRs of each system are stacked on the kit |
| B. Each system like Lung-RADS | A domain package of its own, report included | Full freedom of wording; start at once | About 5,700 domain lines for Lung-RADS; each safety fault fixed five times |
| C. Everything in YAML, rules too | No Python per system | Fewest files | Refused by ADR 0012 and 0014: harder to check against the ACR page |

Lung-RADS and TI-RADS keep their own renderers: their golden reports are fixed, and moving them gains nothing now.

## Design: the kit

### Files

```text
backend/app/domain/common/llm_answer.py    answer -> suggestions (from lungrads/extraction.py)
backend/app/domain/common/negation.py      leave out a denied finding (from lungrads/negation.py)
backend/app/domain/common/pack_report.py   template + fields + result -> report document
backend/app/services/rads/pack_system.py   PackSystem: RadsSystem for any pack; a system subclasses it
backend/app/schemas/rads_result.py         ExamResult, LesionResult
ui/src/rads/pack/                          category bar, lesion score, template editor texts
```

A system then is: `data/forms/<form_id>/`, `domain/<system>/` (inputs and decision table, and nothing else),
`messages/<system>.py`, a subclass of about 50 lines, `ui/src/rads/<system>/system.js`.

### What the pack says about the report

A new block `report` in `ontology.yaml`. It holds wording and order, never a condition on a category.

```yaml
report:
  lesion_name: Tổn thương          # "Khối" for breast and adnexa
  sections:                        # the organ sections, in print order
    seminal_vesicles:
      title: Túi tinh
      normal: Hai túi tinh không thấy bất thường tín hiệu.
      fields: [seminal_vesicles.status, seminal_vesicles.description]
  lesion_lines:                    # one sentence per row; a row with no value is left out
    - [nodule.zone, nodule.sector, nodule.size]
    - [nodule.t2w, nodule.dwi, nodule.dce]
  conclusion:
    none: Không thấy tổn thương nghi ngờ.
```

Each field prints its value's `report` phrase, or "label: value". Values that mean "nothing abnormal" carry
`benign: true` (the key exists in `PackValue`); this one mark drives both the report and the negation check.

### Templates

`ReportTemplate` with `section`, `custom` and one new block type, `lesions`. Formatting (ADR 0016) comes with it.

- Each pack ships `normal.json` and `lesion.json`. Both can be copied and edited by physicians
  (`custom_templates = True`): titles, order, on/off, technique, normal sentences, free text.
- The fields of a section come from the pack, not from the template. A custom template can therefore reword
  or hide a section but cannot lose a finding.
- `template_copy_key = "template_snapshot"`, so a signed report keeps its template. No migration.

**When a hospital template arrives:**

| What differs | What changes | Code |
| --- | --- | --- |
| Titles, order, technique, normal sentences | `templates/*.json` | None |
| How a finding is worded | `report` phrases in `ontology.yaml` | None |
| A new field | A field in `ontology.yaml`; prompt, schema, screen and report follow | None, unless the category depends on it |
| A layout the kit cannot print (a table, a sector drawing) | The kit | Yes, its own PR |

### Safety rules, held by tests over every pack

1. An abnormal value never prints the normal sentence of its section. "Khác" without a description prints `[mô tả?]`.
2. Every value is printed, or a reminder names it, also when its section is off. The test sets every value of every field, one at a time.
3. The normal conclusion needs no lesion, no missing exam input, and an explicit statement that none was seen.
4. A normal sentence nobody dictated stays a "default" until it is confirmed, as today.
5. A size in centimetres is a risk: sizes are stored in mm and the LLM converts. If the quote says "cm" or "phân" and the value is not ten times the spoken number, a reminder shows.

### Category

- Code computes, the physician decides; the printed one is the physician's once confirmed. Same as Lung-RADS.
- Missing input gives no category and a list of what is missing. Nothing is guessed from a partial table.
- "Không đánh giá được" (the score X in PI-RADS) and "not mentioned" (`null`) are different values.
- A rule the ACR text leaves open is marked `awaiting_review` and shown as "chờ bác sĩ duyệt".
- Management text is the pack's translation of the ACR table. Where the standard gives none, none is printed.

### API

Additive, left out when empty: `ReportRead.result`, `NoduleView.result`, `PatientStudy.form_id`.

```text
ExamResult   { category, computed_category, category_source, complete, label, management,
               missing[], notices[], awaiting_review[], rules[], rules_version, applicable }
LesionResult { category, complete, missing[], rules[], measures{} }
```

`missing`, `rules` and `notices` are codes or field paths; the texts come with `GET /field-definitions`.

### Reading

Prompt and schema come from the ontology as for Lung-RADS. Each pack has its own few-shots. `PackField` gets
`axes` (default: long and short axis), used by the registry, the schema and the screen. `level_shorthand` stays
off, so "T2 4 điểm" is a T2-weighted score, and a test holds it.

### UI

One category bar and lesion score, drawn from `result` and the pack's categories. A system adds its names, colours
and order names per form. Nothing in it computes. The case dialog already picks the form from the template, so
ultrasound or mammography is chosen by choosing the template.

## Design: the systems

Thresholds below were read on the page images of the ACR documents, because text extraction drops "≤" and "≥".
Every row becomes a rule row in the pack with its page, and a test on both sides of each limit.

### PI-RADS v2.1 (`pirads-2-1`)

Per lesion the physician dictates the scores; code combines them (p. 11, 16, 24).

| Zone | Deciding score | Changes |
| --- | --- | --- |
| Peripheral | DWI 1–5 = category | DWI 3 with DCE positive → 4. DCE X → stays 3 |
| Transition | T2W 1–5 = category | T2W 2 with DWI ≥ 4 → 3. T2W 3 with DWI 5 → 4 |
| Either, DWI = X | T2W 1–5 = category | T2W 3 with DCE positive → 4 |
| DWI and DCE both X | No category: staging only | |

- Exam: the highest lesion. No suspicious lesion, said by the physician → PI-RADS 1 (p. 13).
- T2W = X has no table: incomplete.
- Reminders, not changes: score 4 with a size ≥ 15 mm, or 5 with a size < 15 mm and no extraprostatic extension (p. 18, 20).
- Central zone and anterior stroma: the physician says which zone's criteria apply. ACR states this for the stroma (p. 14); for the central zone it is `awaiting_review`.
- Up to four lesions, index lesion first: highest category, then extraprostatic extension, then size (p. 12). More than four gives a reminder only.
- Volume = three diameters × 0.52; PSA density = PSA / volume. Both are printed as computed, only when all inputs are present.
- **No management text**: v2.1 gives none (p. 10).

Sections: kích thước và thể tích; chất lượng hình; chảy máu; vùng ngoại vi; vùng chuyển tiếp; [tổn thương]; vỏ
bao và bó mạch thần kinh; túi tinh; hạch chậu; bàng quang và tạng chậu khác; xương. Exam fields: PSA with date,
earlier biopsy, earlier treatment (after treatment PI-RADS does not apply, p. 24).

### O-RADS Ultrasound v2022 (`orads-us-2022`)

Size is the single largest diameter. CS = colour score 1–4, pp = papillary projections.

| Lesion | O-RADS |
| --- | --- |
| No lesion; before menopause also a follicle (simple cyst ≤ 3 cm) or corpus luteum | 1 |
| Any other simple cyst; unilocular or bilocular smooth cyst: < 10 cm / ≥ 10 cm | 2 / 3 |
| Typical haemorrhagic cyst, dermoid, endometrioma: < 10 cm / ≥ 10 cm | 2 / 3 |
| Typical paraovarian cyst, peritoneal inclusion cyst, hydrosalpinx | 2 |
| Unilocular, irregular wall, no solid part | 3 |
| Bilocular, irregular, no solid part | 4 |
| Multilocular smooth, no solid part: < 10 cm and CS 1–3 / ≥ 10 cm and CS 1–3 / CS 4 | 3 / 4 / 4 |
| Multilocular irregular, no solid part | 4 |
| Unilocular with solid part: 0–3 pp / ≥ 4 pp | 4 / 5 |
| Bilocular or multilocular with solid part: CS 1–2 / CS 3–4 | 4 / 5 |
| Solid smooth: CS 1 / CS 2–3 shadowing / CS 2–3 not shadowing / CS 4 | 3 / 3 / 4 / 5 |
| Solid, irregular outline | 5 |
| Ascites or peritoneal nodules without another cause | 5 |

- Management depends on menopause and, in category 2, on lesion and size; the pack holds each row. Menopause is asked. Age is used only when the physician says it is uncertain or the uterus is absent (> 50 years), and is shown as derived.
- A haemorrhagic cyst ≥ 5 years after menopause is not "typical": no category until it is described again (Classic Benign Lesions table).
- Ascites with only category 1–2 lesions: a reminder to consider other causes, no automatic 5; `awaiting_review`.
- Exam: the highest lesion. An ovary not seen is "not applicable", not 0; 0 is set by the physician (Governing Concepts 2).

Sections: tử cung; nội mạc tử cung; buồng trứng phải; buồng trứng trái; [khối phần phụ]; dịch ổ bụng; nốt phúc
mạc. Uterus and endometrium are outside O-RADS and are described only.

### LI-RADS CT/MRI v2018 (`lirads-ctmr-2018`)

First: does it apply? Cirrhosis, chronic hepatitis B, or current or earlier HCC; not under 18, nor with
cirrhosis of congenital fibrosis or vascular cause (p. 6). Otherwise there is no category and a reason.

Then, in this order (p. 8): not evaluable → LR-NC; definite tumour in vein → LR-TIV; definitely benign → LR-1;
probably benign → LR-2; targetoid or other LR-M criterion → LR-M; else the table. The physician judges the first
five; code never infers "benign".

| Additional major features (washout, capsule, threshold growth) | No APHE, < 20 mm | No APHE, ≥ 20 mm | Nonrim APHE, < 10 mm | Nonrim APHE, 10–19 mm | Nonrim APHE, ≥ 20 mm |
| --- | --- | --- | --- | --- | --- |
| None | LR-3 | LR-3 | LR-3 | LR-3 | LR-4 |
| One | LR-3 | LR-4 | LR-4 | LR-4 if capsule; LR-5 if washout or growth | LR-5 |
| Two or more | LR-4 | LR-4 | LR-4 | LR-5 | LR-5 |

- APHE = arterial phase hyperenhancement. Washout counts only when nonperipheral. Rim APHE is an LR-M sign.
- Threshold growth: ≥ 50 % in ≤ 6 months (p. 4). As dictated; computed from two sizes and dates only when the physician says nothing of it. A difference is reminded (owner decision, 2027-01-02).
- Ancillary features are optional for the radiologist (p. 9). Code shows the possible change; it is applied only when the physician accepts it: one step, never up to LR-5, none when both kinds are present.
- A size between 19 and 20 mm reads as < 20; `awaiting_review`.
- A feature not mentioned is missing, with a reminder. ACR's "if unsure, absent" applies when the physician says it is unclear.
- There is no exam category in LI-RADS. The case list shows the observation of most concern, in the order TIV, 5, M, 4, 3, 2, 1, NC. This order is ours, for the list only, and is never printed.
- Treated lesions are described and get no category. Their v2024 algorithms are separate documents (see "Later").

Sections: hình thái gan; [tổn thương]; tĩnh mạch cửa và tĩnh mạch gan; đường mật, túi mật; lách và dấu hiệu tăng
áp cửa; dịch ổ bụng; hạch; tạng khác. Management per category from p. 14.

### BI-RADS v2025 (`birads-us-2025`, `birads-mg-2025`)

**BI-RADS has no decision table.** The standard gives words for findings and categories with a likelihood; the
radiologist chooses. So code computes nothing: `computed_category` stays empty and the bar waits for the
physician. Inventing a score would be our medicine, not the ACR's.

| Category | Likelihood of malignancy | Management |
| --- | --- | --- |
| 0 | – | More imaging, or earlier images for comparison (two different texts) |
| 1, 2 | Essentially 0 % | Routine screening |
| 3 | > 0 to ≤ 2 % | 6-month follow-up, then continued surveillance |
| 4A / 4B / 4C | > 2 to ≤ 10 % / > 10 to ≤ 50 % / > 50 to < 95 % | Tissue diagnosis |
| 5 | ≥ 95 % | Tissue diagnosis |
| 6 | Proven | Follow-up with surgeon or oncologist; local therapy when appropriate |

- Checks only: no category; category 1 with a described finding; 4 without A, B or C; breast sides that differ from the exam category. More checks need a physician (question B-2).
- Ultrasound fields: tissue pattern, glandular component; mass shape, orientation, margin, echo pattern, posterior features; non-mass lesion; calcifications; associated features; special cases; lymph nodes; side, clock position, distance from nipple.
- Mammography fields: density A–D; mass shape, margin, density; calcification morphology and distribution; architectural distortion; asymmetry; lymph nodes; dilated duct; associated features; location.
- v2025 words, not the 2013 ones: "lobulated" shape is back; non-mass lesion is new in ultrasound; in mammography "microlobulated" margin, "popcorn", "dystrophic", "punctate" and "milk of calcium" are gone. When a physician says an old term, the prompt maps it as the ACR table of changes does and keeps the quote.
- A category per breast and one for the exam, the most serious of the two. Order for "most serious" when one side is 0 or 6: question B-3.

## Until physicians confirm

All five packs are `0.1-draft`. They are in no default `V2R_FORMS`, and a test holds this. A draft can be signed
only with `V2R_ENV=dev` or in the demo, as today. Every pack has `open_questions`. Golden reports are made only
after a physician has read them.

## Pull requests

Rules: one concern; about 400 changed lines, **never above 800** counting tests and data; a PR that grows past
that is split. All are opened as soon as they are ready, each based on the one it needs. **Before merging, the
base of a stacked PR must be changed to `develop`**; each description says so and names its predecessor.

| # | Branch | Content | Base | Lines, about |
| --- | --- | --- | --- | --- |
| 0 | `docs/rads-expansion-spec` | This document | develop | 360 |
| K1 | `refactor/shared-llm-answer` | G3: answer model, answer reading and negation to `common`; Lung-RADS output unchanged. ADR 0017: one shared kit, and new systems no longer wait for a hospital template (amends ADR 0012) | develop | 450 |
| K2 | `feat/pack-report` | `report` block, `lesions` block, renderer, safety tests 1–4 on a test pack (G1, G2) | K1 | 750 |
| K3 | `feat/pack-system` | `PackSystem`, templates physicians edit, axes (G5), cm reminder; `fake-rads-1` moves onto it | K2 | 700 |
| K4 | `feat/exam-result-api` | G4, G6 in the API; `docs/api.md` | develop | 250 |
| K5 | `feat/pack-ui` | Category bar, lesion score, template editor, history row, order name per form (G6, G7) | K4 | 600 |
| K6 | `test/pack-eval` | One evaluation scorer for every pack; no paid run | K3 | 500 |

Then the same four PRs for each system. The systems do not depend on each other. Steps a and b need nothing of
the kit (the pack loader already accepts the new keys), so they start from `develop` while the kit is in review.

| Step | Content | Base | Lines, about |
| --- | --- | --- | --- |
| a `data/<system>-pack` | Fields, wording, rule rows with pages, open questions | develop | 500–700 |
| b `feat/<system>-rules` | Inputs, decision table, both sides of each limit, each row against the pack | a | 500 |
| c `feat/<system>-form` | Class, prompt, few-shots, two templates, registry line, contract sample | K3, with b and K4 merged in | 500 |
| d `feat/<system>-ui` | `system.js`, listing, synthetic evaluation cases, guide and handover | c, K5 merged in | 350 |

| Order | System | PRs | Why here |
| --- | --- | --- | --- |
| 1 | PI-RADS | 4 | Already announced as next; the smallest table |
| 2 | O-RADS | 4 | Ultrasound, close to the TI-RADS workflow; the fullest table, so it tests the kit |
| 3 | LI-RADS | 4 | Most judgement before the table |
| 4 | BI-RADS ultrasound, then mammography | 3 + 3 | No table, so there is no step b and its few checks go into step c; waits for D2 to be offered, not to be built |

In total 7 + 18 = 25 pull requests. Each system adds one line to the same four lists (`registry.py`,
`test_boundaries.py`, `test_messages_location.py`, `ui/src/rads/index.js`), so systems merged one after another
may conflict there; keep both lines.

Each PR is done when `make check`, the UI tests and the build pass, TI-RADS and Lung-RADS golden files are
unchanged, and (from step c) the case runs from dictation to a printed report with the fake LLM.

## Decisions for the owner

| # | Decision | Proposed |
| --- | --- | --- |
| D1 | Show the draft forms in the online demo? | No, until each has a measured reading. Locally through `V2R_FORMS` |
| D2 | Ask the ACR about permission for the four systems, and a BI-RADS software licence (RADS@acr.org) | Ask now; BI-RADS is offered nowhere before the answer |
| D3 | Paid LLM runs to measure the new prompts | None in these PRs. The 50,000 ₫ limit was set for Lung-RADS and is not reused without a new decision |
| D4 | Who reviews each pack: urology/prostate, gynaecology, liver, breast | One named radiologist per system |

## Questions for the physicians

In Vietnamese, to be sent as they are. None blocks building.

- **Chung-1.** Xin mẫu báo cáo (đã xóa thông tin người bệnh) cho từng loại: MRI tiền liệt tuyến, siêu âm phụ khoa, CT/MRI gan, siêu âm vú, nhũ ảnh.
- **Chung-2.** Kết luận ghi tất cả tổn thương hay chỉ tổn thương đáng ngại nhất? Có in khuyến nghị của ACR không?
- **P-1.** Khoa chụp tiền liệt tuyến có tiêm thuốc (mpMRI) hay không tiêm (bpMRI)? Có đọc điểm T2W, DWI riêng không?
- **P-2.** Vị trí tổn thương: theo sơ đồ 41 vùng của PI-RADS hay mô tả bằng lời?
- **O-1.** Bác sĩ có đọc điểm màu (1–4) và tình trạng mãn kinh không? Kích thước đọc theo cm hay mm?
- **L-1.** Với gan, khoa dùng LI-RADS của ACR hay hướng dẫn khác (Bộ Y tế, APASL)?
- **L-2.** Dấu hiệu phụ trợ: có dùng để nâng hoặc hạ mức không?
- **B-1.** Khoa đang dùng BI-RADS 2013 hay v2025? Siêu âm vú và nhũ ảnh báo cáo chung hay riêng?
- **B-2.** Những kết hợp nào cần nhắc (vd bờ tua gai mà chọn mức 2)?
- **B-3.** Một bên mức 0 hoặc 6, bên kia mức khác: mức chung của lần khám ghi thế nào?

## Risks

| Risk | Answer |
| --- | --- |
| The hospital template differs a lot | Wording and order are data. A new layout is one PR in the kit, for all systems |
| The kit fits nobody well | PI-RADS and O-RADS are written against it first. A system may override one method; the kit gets no option that only one system uses |
| A wrong threshold | Rule rows cite the page; tests on both sides; a physician reviews; draft until then |
| Vietnamese terms the speech engine does not know | Keyterms from the pack; measured only after D3 |
| A long stack drifts | K1, K4 and every step a start from `develop`; merge the kit first; systems are side by side, not on top of each other |
| 25 PRs, one reviewer | The data PRs need a clinical eye, the code PRs a technical one; they can be read in parallel |

## Later

Not designed here. O-RADS MRI; LI-RADS treatment response v2024, ultrasound surveillance v2024 and CEUS v2027;
BI-RADS MRI and contrast mammography; then NI-RADS (MRI v2025), C-RADS v2023, VI-RADS, PE-RADS v2026 and
CAD-RADS 2.0, all listed by the ACR. Choose by what the hospital reports most.

## Left to the builder

Names of fields and codes, wording of reminders, colours on the existing scale, the format of evaluation cases,
and how a PR that passes 800 lines is split.
