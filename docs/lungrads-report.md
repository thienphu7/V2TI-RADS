# Lung-RADS report

How the app writes a low-dose chest CT (LDCT) lung cancer screening report. This is the
Lung-RADS counterpart of the TI-RADS report (`domain/report/render.py`, ADR 0003).

## Scope and ownership (ADR 0012)

| Piece | Where | Owner | State |
| --- | --- | --- | --- |
| Pack knowledge: fields, Vietnamese wording, Lung-RADS table, open questions | `data/forms/lungrads-2022/ontology.yaml` | Pack author | PR #90 |
| Report templates | `data/forms/lungrads-2022/templates/` | Pack author | This document |
| Report renderer | `backend/app/domain/report/lungrads.py` | Pack author | Next PR |
| Lung-RADS engine (category, 4X, S, growth) | `backend/app/domain/lungrads/` | Core work | Not on the remote yet |
| Form-pack loader, `form_id` on reports, LLM wiring, API, UI | Core | Core work | Not on the remote yet |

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

A lung template (`LungReportTemplate`, `backend/app/domain/report/lungrads_template.py`) holds:

- `id`, `name`, `kind` (`normal` | `nodule` | `custom`), `technique`;
- `form_id`, which defaults to `lungrads-2022`;
- `blocks`: the MÔ TẢ blocks in print order;
- `phrases`: overrides of default sentences, as in TI-RADS.

Each block (`LungTemplateBlock`) has:

- a `type`;
- `enabled`;
- an optional `label`, printed before the sentence ("Màng phổi: …");
- `text`, only for `custom` blocks.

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

Both templates use the technique "Chụp CLVT phổi liều thấp không tiêm thuốc cản quang sàng lọc
ung thư phổi."

`load_lung_templates()` (`backend/app/services/lungrads_templates.py`) reads every
`*.json` file in the pack's `templates/` folder. An invalid file or a repeated id stops the
caller, as for TI-RADS. The TI-RADS loader reads only `data/templates/*.json`, so the two sets
never mix. A test checks this.

## Tests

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
