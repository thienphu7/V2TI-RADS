# Lung-RADS report

How the app writes a low-dose chest CT (LDCT) lung cancer screening report. This is the
Lung-RADS counterpart of the TI-RADS report (`domain/tirads/render.py`, ADR 0003).

Two versions of the standard have a form each: `lungrads-2022`, described here, and the provisional
`lungrads-2026` ([ADR 0015](adr/0015-two-lung-rads-versions-side-by-side.md)). One renderer writes both;
[Lung-RADS v2026](#lung-rads-v2026) lists what differs.

## Scope and ownership (ADR 0012)

| Piece | Where | Owner | State |
| --- | --- | --- | --- |
| Pack knowledge: fields, Vietnamese wording, Lung-RADS table, open questions | `data/forms/lungrads-2022/ontology.yaml` | Pack author | On develop (PR #90); report phrases in this change |
| Report templates | `data/forms/lungrads-2022/templates/` | Pack author | This document |
| Report renderer | `backend/app/domain/lungrads/render.py` | Pack author | This document |
| Lung-RADS engine (category, 4X, S, growth) | `backend/app/domain/lungrads/` | Core work | On develop (PR #95) |
| Form-pack loader, `form_id` on reports, LLM wiring, API, UI | Core | Core work | Branch `feat/lungrads-form` |

The report part does not need the engine or the LLM. It turns field values (`FieldState`, the
same type TI-RADS uses) into the report body (`ReportDocument`). The core work then connects it.

## Sources

The department gave three kinds of lung documents:

1. An English checkbox form, "Lung cancer screening reporting template". It lists which
   findings exist.
2. A Vietnamese form, "Mẫu kết quả sàng lọc ung thư phổi". It gives the conclusion wording by
   Lung-RADS category.
3. Three sample reports, "3 Mẫu LUNG-RADS":
   - sample 1: known lung cancer under follow-up;
   - sample 2: a small benign calcified nodule;
   - a normal report, in English and Vietnamese.

The report follows the samples. Sections, block order, labels and sentences are what the
department already prints.

## Sections

Same four sections as TI-RADS: CHẨN ĐOÁN (from the order), KỸ THUẬT, MÔ TẢ, KẾT LUẬN.

KỸ THUẬT is the template's technique line. Sample 1 and sample 2 add a dose line, "Tổng liều tia
DLP: … mGy.cm".

## Templates

A lung template (`LungReportTemplate`, `backend/app/domain/lungrads/template.py`) holds:

- `id`, `name`, `kind` (`normal` | `nodule` | `custom`), `technique`;
- `form_id`, which defaults to `lungrads-2022`;
- `blocks`: the MÔ TẢ blocks in print order;
- `phrases`: overrides of default sentences, as in TI-RADS.

Each block (`LungTemplateBlock`) has:

- a `type`;
- `enabled`;
- an optional `label`, printed before the sentence ("Màng phổi: …");
- `text`, only for `custom` blocks;
- `heading_marks` and `text_format`, the formatting of the two ([ADR 0016](adr/0016-formatting-stored-as-data.md)).

A type may appear only once, except `custom`.

### Blocks, in the order of the samples

| `type` | `label` | Normal sentence (sample) |
| --- | --- | --- |
| `comparison` | — | "Đối chiếu với phim chụp CLVT phổi liều thấp ngày …:" or "So sánh với phim chụp trước: không." |
| `lungs_airways` | Hai phổi và đường dẫn khí | "Hai phổi và đường dẫn khí bình thường, không thấy tổn thương dạng khối, nốt hay đông đặc trên phim." Nodules, other lung findings, airway and cysts are written here. |
| `pleura` | Màng phổi | "Không thấy bất thường khoang màng phổi hai bên." |
| `lymph_nodes` | — | "Không thấy hạch bất thường trung thất, rốn phổi và hố nách hai bên." |
| `heart` | Tim và màng ngoài tim | "trong giới hạn bình thường." |
| `great_vessels` | — | "Động mạch chủ và thân chung động mạch phổi không thấy giãn." |
| `coronary` | — | "Không thấy vôi hóa động mạch vành." |
| `esophagus` | Thực quản | "không giãn." |
| `bones` | Xương | "trong giới hạn bình thường." |
| `soft_tissue` | — | "Không thấy bất thường phần mềm." |
| `breast` | Tuyến vú hai bên | "không thấy khối bất thường." |
| `neck_base` | Vùng nền cổ | "tuyến giáp có kích thước bình thường." |
| `adrenal` | Tuyến thượng thận hai bên | "không có khối bất thường." |
| `upper_abdomen` | — | Printed only when described (sample 2: fatty liver). |
| `devices` | Thiết bị y khoa | "không có." |
| `custom` | — | The block's own `text`. |

### Built-in templates

| File | `id` | Use | Difference |
| --- | --- | --- | --- |
| `normal.json` | `lungrads-normal` | No nodules | Prints the breast line, as the normal sample does |
| `nodule.json` | `lungrads-nodule` | One or more nodules | Breast line off, as in samples 1 and 2 |

A block that is off is still printed when something was said of its organ, normal or not.

Both templates use the technique "Chụp CLVT phổi liều thấp không tiêm thuốc cản quang sàng lọc
ung thư phổi."

`load_lung_templates()` (`backend/app/services/rads/lungrads.py`) reads every
`*.json` file in the pack's `templates/` folder. An invalid file or a repeated id stops the
caller, as for TI-RADS. The TI-RADS loader reads only its own pack's folder, so the two sets
never mix. A test checks this.

## Renderer

```python
from app.domain.lungrads.render import LungReportContext, LungRadsSuggestion, render_lung_report
from app.services.rads.lungrads import LungRadsSystem

system = LungRadsSystem.load("data/forms")  # load once, at startup
templates, wording = system.templates, system.wording
doc = render_lung_report(
    LungReportContext(
        template=templates["lungrads-nodule"],
        order=order,  # CHẨN ĐOÁN comes from order.clinical_diagnosis
        fields=fields,  # path -> FieldState, as for TI-RADS
        nodule_ids=[1, 2],
        wording=wording,  # report phrases of the pack ontology
        suggestion=LungRadsSuggestion(category="3", s_modifier=False),  # from the engine, optional
        section_edits={},  # hand-edited sections replace rendered lines
        confirmed_defaults=(),  # default phrases the physician accepted
    )
)
```

The renderer is pure, with no I/O, and depends only on the template model, the shared report
schemas and the pack wording it is handed. It does not decide the Lung-RADS category. The engine passes its result in
`LungRadsSuggestion`, and the core work wires the two together.

### Field paths

Paths follow the pack ontology:

- exam and organ fields: `exam.comparison`, `exam.comparison_date`, `exam.dlp_mgy_cm`,
  `exam.known_lung_cancer`, `lungs.other_findings`, `lungs.other_description`,
  `lungs.fully_evaluable`, `lungs.nodule_count`, `airway.*`, `cyst.*`, `pleura.*`, `lymph.*`,
  `heart.*`, `aorta.*`, `pulmonary_artery.diameter_mm`, `coronary.*`, `valve.description`,
  `esophagus.*`, `bones.*`, `soft_tissue.*`, `breast.*`, `neck_base.*`, `adrenal.*`,
  `upper_abdomen.description`, `devices.*`, `incidental.*`, `impression.category`,
  `impression.other`, `recommendation`;
- one group per nodule, `nodules.<id>.<field>`, with fields `attenuation`, `lobe`, `size`,
  `mean_diameter_mm`, `solid_component_*`, `volume_mm3`, `series`, `image`, `juxtapleural`,
  `shape_2d`, `shape_3d`, `margin`, `calcification`, `calcification_pattern`, `fat`, `cavitary`,
  `suspicious_features`, `other_description`, `proven_benign`, `evolution`, `prior_size` and
  `prior_category`.

### What the engine reads besides the values

- **Dates.** `domain/lungrads/dates.py` reads `exam.comparison_date` as YYYY-MM-DD, day/month/year
  or spoken Vietnamese ("hai mươi lăm tháng tám năm hai nghìn không trăm hai mươi sáu"). An
  incomplete or impossible date is not guessed: a reminder asks for it. A date that is not
  written with the day first is printed as DD/MM/YYYY.
- **Kind of exam.** `exam.follow_up_type`, printed only when the physician said it. Otherwise it is
  derived from the two dates (up to 59 days: 1–3 months, 136: 3 months, 273: 6 months, then
  yearly) and shown as derived. "3 → 2" needs the 6-month exam and "4A → 3" the 3-month one; at
  another interval the category is never lower than that step, and a reminder says so. The limits
  are ours and wait for a physician's review.
- **Growth.** An increase above the limit is always reminded when the dictation says otherwise, for
  the nodule and for the solid component, also after 12 months. Only with nothing said, and within
  12 months, does it count as growth.
- **S** is suggested for a mass in the breast, adrenal gland, soft tissue or pleura as well.
- **Rules P1–P7**, where the ACR table says nothing, are rows of `assessment.awaiting_review` in the
  pack. A category that rests on one is marked "chờ bác sĩ duyệt".

### Nothing is lost, nothing is contradicted

Two rules hold for every field (design of 2026-12-24):

1. An abnormal value never prints the normal sentence of its organ. "Khác" or "bất thường" without
   a description prints `[mô tả?]`.
2. A value is in the report, or a reminder names it. `unprinted_fields` returns the fields no
   generated sentence says, and `LUNGRADS_NOT_PRINTED` names them. Fields left out on purpose are
   listed in `NOT_IN_REPORT`: screening eligibility, image quality, how a nodule was measured, and
   the category read for one nodule, which is compared instead.

`backend/tests/unit/domain/lungrads/test_report_completeness.py` sets every value of every field in
both templates, so a new pack field is held to both rules without a new test.

### Provenance

Provenance works as in TI-RADS. Every span carries a status:

- `confirmed` or `suggested`: from the field;
- `missing`: printed as `[… ?]`;
- `default` / `default_confirmed`: a normal sentence the physician did not dictate;
- `record`: data taken from the order;
- `edited`: a section the physician rewrote by hand.

`defaults_in_use` lists the default sentences still waiting for confirmation, so the UI can
ask before signing.

### Where the words come from

| Words | Source | Who changes them |
| --- | --- | --- |
| Phrase for each dictated value ("đặc", "thùy lưỡi phổi trái", "bờ tua gai", "PET/CT", …) | `report` of the value in `ontology.yaml` | Pack author, in the pack |
| Conclusion wording and default management per category | `conclusion`, `conclusion_with_nodules`, `management` of `assessment.categories` | Pack author, in the pack |
| Default sentences for findings not dictated, block labels, section titles | `DEFAULT_PHRASES`, `DEFAULT_LABELS` in the renderer | Template `phrases` override them per template |
| Sentence frame (word order, "Nốt"/"Khối", punctuation) | Renderer code | Code change with a golden-test diff |

`LungRadsSystem.load()` reads the pack once and builds a `LungPackWording`. `wording_from_pack`
refuses a pack that lacks a phrase the renderer prints, and names every gap, so a pack edit
cannot silently drop words from a report. The fields it reads are listed in `PHRASE_FIELDS`.
Values that need no phrase are exempt: normal-type values (`normal`, `none`, `absent`, which
print the template's default sentence), `other` (the dictated description is printed, or
`[mô tả?]`), `yes` and `baseline` (a first exam has no evolution). The names of a wide aorta or
pulmonary artery come from `measurements`. The trailing period of `management` is dropped
because the renderer ends the sentence itself.

### Wording rules

| Rule | Why |
| --- | --- |
| A block prints, in order: the dictated description, after the finding the status names when the description does not repeat it ("có khối. …"); else the phrase for the dictated status; else the default sentence (marked). | Free text such as sample 1's "Không thấy hạch to bất thường trung thất. Rốn phổi phải có hạch nhỏ …" is more precise than any fixed phrase. |
| With a label: "Label: fragment." Without: "Fragment." with a capital first letter. | Matches the samples ("Tim và màng ngoài tim: trong giới hạn bình thường." / "Không thấy bất thường phần mềm."). |
| Nodule sentence: "Nốt/Khối" + attenuation + lobe, then (Se, Im), size, solid component, volume, features, free description, then "– evolution (trước ~ prior size)". | The order of the department form. |
| Mean diameter = (long + short axis) / 2, rounded half up to 0.1 mm. A dictated mean diameter wins. | ACR Lung-RADS v2022, note 4. |
| An opacity with a mean diameter of 30 mm or more is a "Khối". | Fleischner glossary (mass > 3 cm). Sample 1 writes its 29 x 36 mm lesion as "khối". |
| A part-solid nodule without a solid component prints `[phần đặc?]`. | Part-solid nodules of 6 mm or more are classified by the solid component. |
| Evolution is asked for (`[diễn biến?]`) only when a prior exam is available. | Without a prior exam the nodule is baseline. |
| No lung lesion: one sentence, "Hai phổi và đường dẫn khí bình thường, …". With lesions: the lesions, then "Nhu mô phổi còn lại: …", then the airway. | Normal sample, and sample 1. |
| "Nhiều nốt" or "đơn độc" without a described nodule prints "… [mô tả nốt?]" in the description and the conclusion, and no category. | "Không có nốt" was never said (A1). |
| Lungs that cannot be fully evaluated: "Không đánh giá được toàn bộ phổi." instead of the normal sentence. | A4. |
| An airway nodule replaces the "đường dẫn khí bình thường" wording. | So the normal sentence never contradicts a finding. |
| Measured aorta and pulmonary artery diameters print with the department's reference levels (42 / 50 mm, 31 mm), and the sentence before them follows the diameters ("Giãn động mạch chủ lên."). | Normal template; A7. |
| The dose line is always printed: "Tổng liều tia DLP: … mGy.cm", `[DLP?]` when missing. | Samples 1 and 2. |

### Conclusion

1. "Đối chiếu với phim chụp CLVT phổi liều thấp ngày …:" when a prior exam is available.
2. **Known lung cancer** (`exam.known_lung_cancer`): the exam is no longer screening (ACR note
   16). The conclusion is the physician's own text (`impression.other`, or `[kết luận?]` when it
   is missing). No Lung-RADS line and no default recommendation are printed.
3. Otherwise:
   - one line per nodule, with attenuation, lobe, mean diameter, benign calcification and
     evolution; then one line for a cyst and one for an airway nodule. The normal conclusion is
     printed, as a default, only without any of them and with lungs that were fully evaluated.
   - `impression.other`, if dictated.
   - The Lung-RADS line, worded as on the department form ("Nốt nghi ngờ hoặc không xác định –
     phân loại Lung-RADS 4A – dựa trên Lung-RADS phiên bản 2022."):
     - the physician's `impression.category` is printed if set; otherwise the engine's
       suggestion, marked `suggested`; otherwise `[phân loại Lung-RADS?]`;
     - `S` is appended when `incidental.significant` is true, or when the engine suggests it
       and the physician has not said otherwise;
     - category 0 gives its reason: "Chưa hoàn chỉnh (không đánh giá được toàn bộ phổi) – …";
     - category 1 with nodules says "Nốt có đặc điểm lành tính điển hình", because the form's
       "Không có nốt nhu mô phổi" would contradict the description.
   - "Các bất thường có ý nghĩa khác: …": `incidental.description`; else the findings that suggest
     S, marked `suggested`; else `[mô tả bất thường?]` when S is on; else a default.
   - "Khuyến nghị: …": the physician's `recommendation` choices if any. Otherwise the ACR
     management text of the printed category, as a default the physician must confirm.

Default sentences, the version wording ("dựa trên Lung-RADS phiên bản 2022") and management
texts can be overridden per template through `phrases` (keys in `DEFAULT_PHRASES`, plus
`management_<category>`). This lets the department print "phiên bản 2.0" if it settles open
question Q1 that way.

## Lung-RADS v2026

The report of `lungrads-2026` has the same sections, blocks and rules. It differs in:

| Finding | Printed |
| --- | --- |
| Version | "dựa trên Lung-RADS phiên bản 2026" |
| Two axes measured | The mean in whole millimetres, the one the category rests on. 6 x 5 mm prints 6 mm and category 3; the reminder says that the rounding of a half waits for the physicians (P8) |
| Pleural contact, tenting | After "nằm sát màng phổi …", both as yes and as no: "tiếp xúc màng phổi tạng, không co kéo màng phổi" |
| Nodule that is gone | "không còn thấy trên phim này"; size, attenuation and evolution are not asked for |
| Negative PET/CT | "PET/CT âm tính" |
| Consolidation | "Ghi nhận đông đặc phân thùy hoặc thùy phổi." It suggests category 0, which only the physician sets |
| Suspected chronic nodular disease | "Nghĩ tới bệnh dạng nốt mạn tính." |
| Prior category 0 | "Lung-RADS lần chụp trước: 0." |
| Solid or ground-glass part of a cyst | After the cyst, with its change |
| Management | A 4B with a negative PET/CT calls for multidisciplinary discussion. A slow-growing solid or part-solid 4B qualifies for discussion alongside its diagnostic options when the single-interval growth threshold is unmet. |

The category 2 exception for a new solid nodule at the 1–3 month repeat requires evidence of a
prior category 0. To step a stable or decreasing 4B finding down at three months, select the
follow-up explicitly scheduled in place of diagnostic evaluation. Ordinary three-month follow-up
and a date-derived interval keep the prior 4B classification.

These sentences are ours. No physician has reviewed them.

## Golden reports

`backend/tests/unit/domain/test_lungrads_report.py` enters the three department samples as
field values and compares the full printed text with files in
`backend/tests/fixtures/lungrads/`:

| Case | Sample | Shows |
| --- | --- | --- |
| `sample1_known_cancer` | Sample 1 | Known cancer: comparison date, a 29 x 36 mm "khối", free descriptions per organ, the physician's own conclusion, no Lung-RADS line |
| `sample2_benign_calcified` | Sample 2 | A 2 mm benign calcified nodule, the engine suggesting Lung-RADS 1, mild coronary calcification, fatty liver |
| `normal` | Normal sample (VI) | Everything left at default, with the breast line and both diameters |

Differences from the samples are deliberate:

- Sample 2 has no comparison line; the report prints "So sánh với phim chụp trước: không.".
- Sample 2's nodule sentence reads "Nốt đặc thùy dưới phổi phải, đường kính ~ 2 mm, vôi hóa
  dạng lành tính." instead of "Nốt vôi hóa nhỏ lành tính …".
- The Lung-RADS line and the recommendation are new; the samples print neither.
- Sample 1's dashes in free text are typed as "-", as dictation produces them.

After a deliberate wording change, regenerate the golden files and review the diff:

```bash
V2R_UPDATE_GOLDEN=1 uv run pytest backend/tests/unit/domain/test_lungrads_report.py
git diff backend/tests/fixtures/lungrads/
```

The same file tests each rule in the table above:

- mean-diameter rounding;
- "khối" at 30 mm;
- missing solid component;
- evolution asked for only with a prior exam;
- prior size;
- physician vs engine category;
- the S modifier;
- known cancer;
- category 1 with a nodule;
- default vs chosen recommendation;
- airway nodule;
- defaults in use;
- disabled blocks;
- phrase overrides;
- edited sections;
- the dose line;
- the pack gives every phrase the renderer prints, a pack phrase reaches the report, and a
  pack missing a phrase or a category text is refused with the gaps named.

Because the phrases now come from the pack, a wording edit in `ontology.yaml` also shows up as
a golden-file diff.

## Follow-ups

Done by the core work (branch `feat/lungrads-form`):

- **Pack loader.** `LungRadsSystem.load` (`services/rads/lungrads.py`) hands the parsed ontology to
  `wording_from_pack` and reads the templates with `load_lung_templates` from the pack folder.
- **Engine.** `LungRadsSuggestion.category` is the engine's category once the exam is complete;
  `s_modifier` is always false, since S is printed only when the physician sets it.
- **Sizes.** The pack's `nodule.size` is "trục dài x trục ngắn", stored as `long_mm` /
  `short_mm`; `dims_list` reads those keys as well as the TI-RADS ones.
- **Service, API and UI.** The report service prints Lung-RADS cases with this renderer and
  these templates, keeps a copy of the template on signing, and moves a normal case to the
  nodule template once it has a nodule. `GET /templates?form=lungrads-2022` lists them with
  the ones physicians made; "Tùy chỉnh mẫu" in a case edits them (`ui/src/workspace/TemplateEditor.jsx`).

The phrases added with the rules of 2026-12-24 (features behind 4X, changes of a solid component or
a cyst, reasons of a category 0) are ours, not the department's: they wait for a physician's review.

### Templates physicians make

`POST` and `PUT /templates` with a Lung-RADS `form_id` save a template of that version, shared by all
accounts like the TI-RADS ones. `LungRadsSystem.custom_template` checks it:

| Part | Physicians may | Kept from the pack |
| --- | --- | --- |
| Name, kind, technique line | change it | |
| Blocks | reorder, switch off, relabel, add `custom` ones | every block of the form must stay in the list: a finding of a block that is off is still printed, one of a missing block would not be |
| `phrases` | reword the sentences for a normal finding (`EDITABLE_PHRASES`) | wording of findings, aorta and pulmonary artery reference values, recommendations per category, the Lung-RADS version |

Only sentences that differ from the default are stored. The pack's fixed wording is added when the
report is drawn, so a template made from v2026 says "phiên bản 2026". A template of kind `normal`
moves to the pack's nodule template once the case has a nodule, like the built-in one.

## Template tests

`backend/tests/unit/domain/test_lungrads_templates.py` checks:

- the pack has one normal and one nodule template;
- the blocks follow the sample order;
- the breast line is on only in the normal template;
- the TI-RADS loader and the lung loader return different templates;
- invalid templates are rejected.

## Open points

- Report language and form: Vietnamese prose, as in the samples, or the bilingual checkbox
  form (pack `open_questions` Q14). These templates follow the prose samples.
- Samples 1 and 2 print neither the breast line nor the aorta and pulmonary artery diameters of
  the normal template. Templates switch blocks on and off. A physician who wants a different set
  makes a custom template.
