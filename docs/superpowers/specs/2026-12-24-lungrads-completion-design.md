# Completing Lung-RADS: safe report, measured reading, v2026 — design

Date: 2026-12-24. Status: **approved by the owner (2026-12-24)**, with the decisions under
"Decisions for the owner". What still needs a confirmation is built as a provisional version.

## Intent

Bring Lung-RADS from "works end to end, draft pack" to a form that physicians can try in parallel with
their normal report: it never prints a normal sentence over an abnormal finding, its reading is measured
like that of TI-RADS, and it follows the version of the standard the department uses.

Why Lung-RADS now: it and TI-RADS are the only systems with enough department material to build a report.
PI-RADS waits for a complete template (ADR 0012), and the repository has nothing for BI-, LI- and O-RADS.

"Complete" needs one reservation for Lung-RADS. The department gave an English form, a Vietnamese form and
three sample reports (`docs/lungrads-report.md`), but:

- no sample shows a category 2 to 4X, a cyst, an airway nodule or several nodules, and none prints a
  Lung-RADS line;
- the forms mix "version 2.0", v2022 and v1.1 wording (open question Q1);
- the originals are not in the repository, so the pack was not compared with them for this document.

## Goals, non-goals, anti-goals

| | |
| --- | --- |
| Goals | Correct report for every finding the form can hold; a Lung-RADS evaluation; lung vocabulary in speech recognition; readable reminders; v2026 as its own form; a clear gate for leaving `draft` |
| Non-goals | PI-RADS or other systems; image analysis; regex rules for lung dictation; a general rule engine; RIS/PACS; use on real patients (hospital, legal and privacy decisions) |
| Anti-goals | A wrong "normal" sentence that looks finished; a category that hides missing data; results tuned on the test set; a change of an already signed report |

## What exists, and what is wrong

In place: pack with 75 fields and 36 rule rows, engine with boundary tests, prompt, two templates, report,
category bar, API, and one real dictation run end to end (2026-12-24).

The faults below were reproduced on `develop` (`fb79d27`) by passing field values through the engine and
the report renderer, unless marked "code".

### A. The report contradicts the findings

| # | Input | What happens |
| --- | --- | --- |
| A1 | "Nhiều nốt" is set, but no nodule is described | **Category 1**, "Không có nốt nhu mô phổi", 12-month CT, no reminder |
| A2 | Bones, soft tissue, pleura or other lung findings = "Khác" | The normal sentence is printed: "Xương: trong giới hạn bình thường" |
| A3 | Breast = "Có khối", nodule template (breast line off) | The mass is not in the report, and no reminder says so |
| A4 | Lungs cannot be fully evaluated (category 0) | "Hai phổi … bình thường"; the reason for the 0 is not printed |
| A5 | Only a thick-walled cyst or a segmental airway nodule (4A) | The conclusion says "Hiện không thấy khối - nốt bất thường" above a 4A line |
| A6 | S is on, or the aorta is 45 mm, or coronary calcification is severe | "Các bất thường có ý nghĩa khác: không thấy bất thường…" |
| A7 | Ascending aorta 45 mm | "Động mạch chủ … không thấy giãn", then the 45 mm line |
| A8 | Features behind 4X (pleural invasion, metastasis), component growth, cyst change, prior category | Used by the engine, never printed |
| A9 | Heart, oesophagus, neck, adrenal = abnormal | "có bất thường" with no field to describe it |

In A2 and A4 to A7 the wrong sentence is a "default" that the physician is asked to confirm. "Xác nhận mặc
định" confirms all of them at once, so this is a weak barrier.

### B. The category misses information

| # | Fault | Effect |
| --- | --- | --- |
| B1 | Growth counts only up to 366 days, and the reminder is skipped when "ổn định" was dictated | 6 → 8.8 mm in 372 days, "ổn định": 4A with **no** reminder. In 360 days the reminder appears. Yearly screening often exceeds 366 days |
| B2 | A date such as "25 tháng 8 năm 2026" is not understood | The interval is unknown |
| B3 | The kind of follow-up (3 or 6 months) cannot be entered (code) | "3 → 2" and "4A → 3" are applied at any interval |
| B4 | Prior solid component and prior volume cannot be entered (code) | Growth of the solid component cannot be checked |
| B5 | A breast, adrenal or soft-tissue mass is not passed to the S suggestion | S is not suggested |
| B6 | Rules P1–P5 have no row in the pack; P6 and P7 are open | Used by the engine without a physician's decision (`docs/forms/lungrads/`) |

### C. Reading, screen and measurement

| # | Fault |
| --- | --- |
| C1 | "T4" becomes "tirads 4" before the LLM reads it (vertebra T4, tumour stage T2) |
| C2 | Speech recognition gets thyroid terms only. On TI-RADS, keyterms cut term errors from 8.9 % to 1.5 % |
| C3 | The prompt has one example and no format for dates; it has never been scored |
| C4 | The bar shows codes: "GROWTH_NOT_DICTATED", "Gợi ý thêm S: coronary.calcification", "mức 0: infection". The UI test passes because its sample data holds Vietnamese text the API never sends |
| C5 | No Lung-RADS evaluation set or scorer; the edit rate counts the LLM as "none" |
| C6 | The LLM can turn a negation around (seen on TI-RADS, 2 of 9 runs). Lung-RADS has no second reader at all |

### D. The standard has moved

The ACR released **Lung-RADS v2026 in November 2026**. The pack encodes v2022. Differences that change a
category or a recommendation:

| Topic | v2022 (pack) | v2026 |
| --- | --- | --- |
| Measuring | Mean to 0.1 mm | Axes rounded to whole mm, then the mean to whole mm |
| Growth in 12 months | > 1.5 mm, or > 2 mm³ | ≥ 2 mm; volumes removed |
| Juxtapleural < 10 mm | 2 | 1; must touch the pleura, without tenting or tethering; also when growing |
| Ground glass < 6 mm, baseline or new | 2 | 1 |
| Ground glass ≥ 30 mm, growing | No row (engine: 3, rule P2) | 4B |
| Slow-growing solid | 4B | 2 below 8 mm, 4B from 8 mm |
| Slow-growing part-solid | 4B | 4B when the solid component is ≥ 4 mm |
| Subsegmental airway nodule, growing | No row (engine: by size, P3) | 4B |
| Airway content with air, no nodule | 2 | Not classified |
| Multilocular cyst, no solid part, baseline | 4A | 3 |
| Cyst that becomes multilocular | 4A | 3 |
| Multilocular cyst growing, or new/growing ground glass | 4B | 4A |
| Multilocular cyst with a solid part | – | 4B |
| Category 0 for infection | Suggestive findings | Consolidation, or solid ≥ 8 mm; never twice in a row |
| New solid nodule at the 1–3 month CT after a 0 | By size | 2 |
| 4B stable or smaller at 3 months without work-up | Stays 4B | 4A, then stepped |
| 4A management | 3-month CT, PET/CT | 3-month CT, referral; no PET/CT |
| 4B management | Diagnostic CT, PET/CT, sampling, referral | No diagnostic CT; PET/CT only for ≥ 8 mm solid |
| Names | "Có thể lành tính", "Nghi ngờ"… | By suspicion: low, moderate, high, very high |

Sources: [ACR change document][change], [ACR table and notes][table]. The ACR texts read for this document
give no date by which sites must change.

## Approaches

| | What | For | Against |
| --- | --- | --- | --- |
| 1. Finish v2022 only | Fix A–C, decide on v2026 later | Least work | The pilot starts on a superseded version; physicians review rules twice |
| 2. Replace v2022 by v2026 | Rewrite the pack in place | One version | Breaks ADR 0012: `lungrads-2022` reports would change meaning |
| **3. Shared fixes first, then v2026 as a second form** (proposed) | A–C once, used by both; then `lungrads-2026` | Saved reports keep their version; most work does not depend on the version; the department can choose late | Two rule tables to keep tested |

Proposed: **3**. A–C apply to both versions. v2022 stays so that its reports open; which version new cases
use is a setting, chosen by the department (decision D1).

## Design

### 1. A report that cannot contradict its fields

Three rules, enforced by a test that sets **every value of every field**, one at a time, in both templates and through the reminders:

1. **An abnormal value never prints the normal sentence of its organ.** "Khác" without a description
   prints `[mô tả?]`.
2. **Nothing is lost.** A value is in the report, or a reminder names it. A finding turns on a block that
   the template left off. Fields that are administrative by design are in an explicit list in the test.
3. **The conclusion follows the lesions,** not only `nodules`: cysts and airway nodules get their own
   line; the normal sentence needs no lesion and lungs that were fully evaluated.

Specifically:

- A1: "nhiều nốt" or "đơn độc" without a described nodule makes the exam incomplete. No category is printed.
  "None" together with described nodules gives a reminder, and cysts and airway nodules are no longer
  counted as nodules.
- A4: a category 0 prints its reason in the description and the conclusion.
- A6: with S on or a suggested reason, the line prints the findings behind it, marked as a suggestion, or
  `[mô tả bất thường?]`. It never prints "không thấy".
- A7: the sentence follows the measured diameters, with the department's limits already in the pack.
- A8, A9: phrases in the pack for the features behind 4X; description fields for heart, oesophagus, soft
  tissue, breast, neck, adrenal, airway and cyst; `devices.status`.

New pack fields are additions: no field, value or key is renamed, no migration. Answers with schema `0.1`
still load. Signed reports keep their text; open drafts are rebuilt with the corrected one.

Signing stays as decided on 2026-12-09: only a category that differs blocks it. A1 needs no new block,
because the category is simply missing.

### 2. Engine inputs

- B1: when a measured increase passes the limit, always remind, also after 12 months and when "ổn định"
  was read. The category does not change on its own; what it should be is question P-3.
- B2: one date reader for ISO, day/month/year and spoken Vietnamese dates; the prompt asks for ISO. An
  unreadable date gives a reminder.
- B3, B4: fields for the kind of follow-up and the prior solid component. When not dictated, the kind is
  derived from the two dates, and shown as derived.
- B5: masses in other organs reach the S suggestion.
- B6: P1–P7 become rows of the pack with the physicians' answer. Until then the report view marks a
  category that rests on one of them as "chờ bác sĩ duyệt".

### 3. Reading

- The "T4 → tirads 4" step belongs to TI-RADS: the form decides which clean-up its text gets. The TI-RADS
  output stays byte for byte the same.
- Each form supplies its keyterms. For lungs they come from the `say` phrases of the pack, without numbers
  and without negated phrases (the rule already in `biasing.py`), at most 100. The ElevenLabs mode comes
  first; for Nhanh only if a measurement shows a gain.
- Prompt `v2`: dates, several nodules, prior sizes, organs with an abnormality, negation, and 3–5 examples
  that are not in the test set. `v1` stays, for comparison.
- **Negation (C6).** Code checks each abnormal value against its own quote: when the quote contains a
  negation, the value is flagged for a second look. It only warns. It reads the quote, not the dictation,
  and never sets a value, so ADR 0012 ("no rules read the dictation") holds. **Decision D3.**

### 4. Screen

Codes become Vietnamese in the backend messages, and fields are named by their pack label. The UI test uses
a response recorded from the API. `edit_rate.py` asks the system for its LLM answer instead of reading the
TI-RADS key.

### 5. Evaluation

**Data.** 120 synthetic dictations: 20 for prompts, 100 for the test, which stay unseen while the prompt is
written. Values are chosen first, then the text is written from them, so the expected answer is exact.
Covered: every category, both sides of each size limit, 0/1/several nodules, follow-up with growth and
stability, cysts, airway, S, known cancer, corrections while speaking, negations, T4 and cT2N0M0. The expected
category is worked out from the ACR table by a person, not by our engine. 40 of the test cases are
recorded by at least three readers, not from patients.

**Measures.** Per field: right, wrong, missed, invented. Then the category, three runs per case (an LLM can
answer differently), latency and cost.

| Gate to a parallel trial (proposed) | Value |
| --- | --- |
| Edit rate per field, upper end of the 95 % interval | < 10 % (board) |
| Latency p95 / cost p95 | < 25 s / < 500 ₫ (board) |
| Category lower than expected without any reminder | 0 in the test set, in all three runs |
| Abnormal finding printed as normal, or lost | 0 |
| Negation turned around without a warning | 0 |

Zero errors in 100 cases still allows a true rate of about 3 %. The gate opens a trial **next to** the
normal report, not use in its place.

Cost, estimated from the TI-RADS measurements (LLM p95 22 ₫, whole pipeline p95 250 ₫ per case): about
20,000 ₫ for one full round (300 text runs, 40 recordings). The lung prompt has its own length, so the first ten cases give the real figure.

The first measurement is taken **before** any change to prompt or keyterms, so the gain is known.

### 6. Lung-RADS v2026

- New pack `data/forms/lungrads-2026/`: own table, wording, management, prompt and questions.
- Same package `domain/lungrads/`. Measuring, growth and the category table become one module per version
  behind the existing `assess_exam`; field reading, checks, layout and report stay shared. Two versions of
  one system are not two systems, so there is no copy and no general rule engine.
- One line in `registry.py`; the UI lists both forms under "Lung-RADS". The keys `lungrads` and
  `lungrads_extraction` are shared, with additions only.
- New inputs: touching the pleura, tenting; the solid or ground-glass part of a cyst; consolidation;
  suspected chronic nodular disease; prior category 0; negative PET/CT; resolved.
- A test shows that a `lungrads-2022` report opens and prints unchanged when only `lungrads-2026` is offered.
- A new ADR records two versions living side by side. The cross-check test (each row of the pack against
  the engine) runs for both.

**Gap in the ACR text:** neither document says how to round a half. 6 × 5 mm has a mean of 5.5: read as 6 it
is category 3, read as 5 it is category 2. This is question P-2; see "Provisional until confirmed".

## Decisions for the owner

| # | Decision | State |
| --- | --- | --- |
| D1 | Version | **Decided:** approach 3; new cases use v2026 only after the physicians confirm it |
| D2 | Gate values in section 5 | Open. The values in the table are used provisionally, to report against |
| D3 | Negation check on the LLM's quotes | **Decided:** yes, as a warning only; it never changes a value. **Changed 2026-12-26 (owner):** the denied value is left empty, with the reminder (ADR 0012, amendment) |
| D4 | Paid API runs on synthetic text and voices | **Decided:** stay inside a free quota. Where a service has none, at most **50,000 ₫ in total** over all runs. A run that would pass this is not made for now |
| D5 | Who reads the 40 recordings, and which physician reviews | Open. No recordings until then |

### Provisional until confirmed

- `lungrads-2026` is built as a `-draft` pack. No default setting, deployment or demo offers it.
- P-2 (rounding of a half): both readings are computed. When they give different categories, the higher
  one is shown, marked as awaiting confirmation. The choice sits in one place in the code.
- P-3 (growth after 12 months): a reminder only; the category does not change.
- Rules P1–P7, S reasons and new wording: today's behaviour is kept, marked "chờ bác sĩ duyệt".
- Nobody answers a physician's question in their place, and no pack loses its `-draft`.

## Questions for the physicians

In Vietnamese, to be sent as they are. They come before the 14 `open_questions` of the pack, which remain.

- **P-1.** Khoa đang dùng Lung-RADS phiên bản nào, và có chuyển sang v2026 (ACR, 11/2026) không? Phiếu in
  "phiên bản 2.0": báo cáo nên in tên phiên bản thế nào? *(thay Q1)*
- **P-2.** Với v2026, trung bình 5,5 mm (6 × 5 mm) làm tròn thành 6 hay 5 mm?
- **P-3.** Nốt tăng quá ngưỡng nhưng hai lần chụp cách nhau hơn 12 tháng (vd 372 ngày): coi là tăng, tăng
  chậm, hay để bác sĩ chọn?
- **P-4.** Những phát hiện nào cần nhắc thêm S? *(Q11)*
- **P-5.** Duyệt các quy tắc P1–P7 mà ACR v2022 không ghi rõ (`docs/forms/lungrads/`).
- **P-6.** Xin mẫu báo cáo đã xóa thông tin người bệnh cho: mức 2, 3, 4A, 4B/4X; nhiều nốt; nang; nốt đường
  thở; ca tái khám có so sánh.
- **P-7.** Khi có nhiều nốt, kết luận ghi tất cả hay chỉ nốt nghi ngờ nhất?

## Order of work

Each row is one pull request into `develop`, reviewed and merged by the owner.

| # | Content | Needs | Done when |
| --- | --- | --- | --- |
| 1 | Report rules (A1–A9) | – | The every-field test passes, and is seen to fail on today's code |
| 2 | Evaluation set, scorer, first measurement | – | Dated file in `eval/results/`; text only, within D4 |
| 3 | Reading: T4, keyterms, prompt v2, negation (C1–C3, C6) | 2 | Measured against 2 on the same cases; TI-RADS golden files unchanged |
| 4 | Engine inputs (B1–B5) | – | Tests on both sides of each limit |
| 5 | Screen text and edit rate (C4, C5) | – | No code visible in the bar; checked in the browser |
| 6 | `lungrads-2026` | 1, 4 | Provisional draft pack. Cross-check of each table row; 2022 reports unchanged |
| 7 | Physicians' answers, golden reports, recordings, gate | P-1 to P-7, D2, D5 | Every gate value met; pack version without `-draft` |

1 to 6 start on approval. 6 is written while P-1 and P-2 are open, but is not offered before the answers.
7 depends on people outside the team and has no date.

Tests are written first. Existing Lung-RADS golden files change only where a row above says so; each change
is shown in the pull request and reviewed by a physician before 7. TI-RADS golden files do not change.

## Risks

| Risk | Answer |
| --- | --- |
| Physicians answer late | 1–5 do not wait; the pack stays a draft, which cannot be signed outside development and the demo |
| Synthetic text is easier than real dictation | The trial runs next to the normal report; the edit rate is measured there |
| The prompt (12,000 characters today) grows too long | Measure latency; split by section only if a limit is missed (ADR 0013) |
| Several nodules are mixed up | A separate score for "right value on the right nodule" |
| Two versions drift apart | Shared code for everything but the table; both run the same tests |

## Left to the builder

Names of new fields and modules, wording of reminders (reviewed by a physician), the format of the
evaluation files, and how the engine is split into version modules.

[change]: https://edge.sitecorecloud.io/americancoldf5f-acrorgf92a-productioncb02-3650/media/ACR/Files/RADS/Lung-RADS/LungRADS-v2026-Change-Document.pdf
[table]: https://edge.sitecorecloud.io/americancoldf5f-acrorgf92a-productioncb02-3650/media/ACR/Files/RADS/Lung-RADS/Lung-RADS-v2026-Table-and-Notes.pdf
