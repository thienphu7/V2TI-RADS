# Glossary

Words used in the code and the documents. The values and thresholds that count are those of each
form pack's `ontology.yaml`; this page only explains.

## Medical

| Term | Meaning | In the code |
| --- | --- | --- |
| RADS | Reporting and Data System: a standard for describing and grading findings | A system, a form |
| ACR | American College of Radiology, publisher of these standards | `standard` in `pack.yaml` |
| TI-RADS | For thyroid nodules on ultrasound. Points for five features give a level TR1–TR5 | `tirads` |
| Lung-RADS | For lung-cancer screening with low-dose CT. One category per exam, 0–4X | `lungrads` |
| S (Lung-RADS) | Added when there is a significant finding other than lung cancer | `s` |
| PI-RADS, BI-RADS, LI-RADS, O-RADS | Prostate, breast, liver, ovary and adnexa. Drafts, offered nowhere | `pirads`, `birads`, `lirads`, `orads` |
| Nốt, nhân | Nodule; physicians say both | `nodule` |
| Thùy, eo | Lobe, isthmus of the thyroid | `lobe`, `gland.*` |
| Thành phần | Composition: cystic, spongiform, mixed, solid | `composition` |
| Độ hồi âm | Echogenicity: how bright the nodule is | `echogenicity` |
| Rộng hơn cao, cao hơn rộng | Shape: wider than tall, taller than wide | `shape` |
| Bờ | Margin | `margin` |
| Nốt tăng âm, vôi hóa | Echogenic foci, calcification | `echogenic_foci` |
| Vi vôi hóa | Punctate echogenic foci | `punctate_echogenic_foci` |
| Tỷ trọng: đặc, bán đặc, kính mờ | Attenuation of a lung nodule: solid, part-solid, ground-glass | `attenuation` |
| Hạch | Lymph node | `lymph.*` |
| FNA, chọc hút | Fine-needle aspiration, a biopsy | `fna` |
| CLVT liều thấp | Low-dose CT (LDCT) | `LDCT` |

## Report and case

| Term | Meaning | In the code |
| --- | --- | --- |
| PID | The hospital's patient number | `pid` |
| Chỉ định | The examination order | `order` |
| Chẩn đoán, kỹ thuật, mô tả, kết luận | The four sections of a report | `diagnosis`, `technique`, `description`, `conclusion` |
| Đang soạn, Chờ in, Đã in | Draft, finalized, printed | `status`, `printed_at` |
| Hoàn tất | Sign the report | `finalization` |
| Đề xuất bổ sung | Reminders: red blocks signing, yellow should be added, grey is a note | `issues`, `checklist` |

## Project

| Term | Meaning |
| --- | --- |
| Form, form pack | One version of one RADS system: the folder `data/forms/<form_id>/` |
| Ontology | The file in the pack holding fields, values, wording and numbers |
| ASR | Speech recognition |
| SLM, LLM | The language model that reads the transcript. The code says `slm` for both local and API models |
| VAD | Voice activity detection: finds where speech starts and ends |
| Suggestion | A value read from dictation, not confirmed yet |
| Override | A value the physician set; it wins over any suggestion |
| Default phrase | A normal sentence of the template, unconfirmed until the physician accepts it |
| Evidence | The dictated words behind a suggestion |
| Anchor | What ties a nodule to its place in the dictation when nodules are renumbered |
| Sole source | The LLM alone fills the draft (`V2R_SLM_SOLE_SOURCE`) |
| Golden file | An output kept to detect any change |
| Edit rate | Share of the report's fields a physician had to change |
