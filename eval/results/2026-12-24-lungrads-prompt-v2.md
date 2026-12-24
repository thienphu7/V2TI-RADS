# Lung-RADS prompt v2 against v1 — 2026-12-24

Question: does prompt v2 read lung dictation better than v1 on the same 100 cases, and does the "T4" fix
(C1) change anything? Baseline: [2026-12-24-lungrads-reading-baseline.md](2026-12-24-lungrads-reading-baseline.md).

## Short answer

1. **v2 is better and becomes the prompt in use.** Values needing an edit fall from 9.3 % to
   **1.5 %** [1.0–2.1]; the paired difference is −7.8 points [−9.7, −6.1].
2. **The category is right in 87 of 91 cases**, up from 82. The 5 gained are cysts and an airway nodule; no
   case got worse. Four cases are still too low with no reminder: LRT-56, 57, 64, 66.
3. **v2 does not fix negation.** 10 of 100 cases, as against 11. The errors moved: v1 turned pleura around, v2
   reads "không thấy giãn phế nang, không xơ hóa" as emphysema and fibrosis.
4. **The new reminder (C6) catches this**: 31 of 32 wrong abnormal values over both prompts, no false
   reminder in 600 readings.
5. **C1 changes nothing measurable** (−0.03 points [−0.12, 0.05]). It is kept because the text sent was wrong.
6. The lung keyterms (C2) are **not measured**: there are no lung recordings.

## Setup

As the baseline: same cases, 3 readings each, same model and settings. v2 was written from the 20 prompt
cases, where it makes no error in one reading, and committed (`e4ab1cb`) before any test score was opened. It
was not changed after. None of the lines of its examples is in a test case.

These scores were measured before the engine-input fields from #119 were added to the ontology.
In the integrated build the generated request is `lungrads-2022-onto0.1-draft-v2-aef5804c`.
The combined request has passed the golden and offline runner checks. It still needs a paid benchmark
run before these scores can be attributed to it. That run:
[2026-12-24-lungrads-merged-forms.md](2026-12-24-lungrads-merged-forms.md).

## Results

| Measure | v1 | v1 + C1 | v2 + C1 |
| --- | --- | --- | --- |
| Edit rate, values said or read | 9.3 % [7.5–11.2] | 9.3 % [7.5–11.2] | **1.5 %** [1.0–2.1] |
| Edit rate, every field of the form | 1.5 % [1.2–1.8] | 1.5 % [1.2–1.8] | **0.2 %** [0.2–0.3] |
| Wrong / missed / invented values | 98 / 205 / 16 | 98 / 204 / 16 | 8 / 19 / 25 |
| Category right in all 3 readings, of 91 | 82 [82–95 %] | 82 [82–95 %] | **87** [89–98 %] |
| Same, waiting for P-1 to P-7, of 9 | 7 | 7 | 7 |
| Category too low without a reminder | 9 / 100 [5–16 %] | 9 / 100 [5–16 %] | 4 / 100 [2–10 %] |
| Category differs between readings | 3 / 100 | 3 / 100 | 3 / 100 |
| Negation turned around, any reading | 11 / 100 [6–19 %] | 11 / 100 [6–19 %] | 10 / 100 [6–17 %] |
| Abnormal finding lost, any reading | 7 / 100 [3–14 %] | 7 / 100 [3–14 %] | 3 / 100 [1–8 %] |
| Latency p50 / p95 | 3.8 / 5.2 s | 3.8 / 5.4 s | 3.4 / 5.1 s |
| Cost mean / p95 | 7.8 / 10.9 ₫ | 7.8 / 10.9 ₫ | 8.8 / 13.5 ₫ |

By run, v2: 1.5 / 1.6 / 1.5 %. Without a warm prompt cache a case costs about 29 ₫ with v2 and 25 ₫ with v1.
In "v1 + C1" only the 15 readings whose text C1 changes were asked again.

### What v2 still gets wrong

| Field | Right | Wrong | Missed | Invented | Why |
| --- | --- | --- | --- | --- | --- |
| `lungs.other_findings` | 18 | 0 | 0 | 16 | Denied findings read as present |
| `exam.years_since_quit` | 0 | 6 | 0 | 0 | The number reader writes "8 năm" as "8 5"; read as 8.5 |
| `pulmonary_artery.diameter_mm` | 9 | 0 | 0 | 6 | 0 mm for a size nobody said |
| `nodule.evolution` | 259 | 0 | 5 | 1 | |
| `cyst.type` | 17 | 0 | 4 | 0 | "nay trở thành nhiều ngăn", "nang đa thùy … tăng kích thước" |
| `airway.nodule` | 98 | 1 | 3 | 1 | Nodule in a lobar bronchus, not among the pack's phrases |

These were seen on the test cases, so they were not fixed here: a v3 needs new unseen cases.

### The reminder on negated quotes (C6)

| | v1 | v2 |
| --- | --- | --- |
| Abnormal values read from a denial | 16 | 16 |
| Reminder shown | 15 | 16 |
| Reminder on a right value | 0 | 0 |

The one missed: the model left the "không thấy" out of its quote. The check reads only the quote, so it
cannot see that. Its word list was written before these scores were opened.

## Spend

| Run | Calls | Prompt tokens (cached) | Output tokens | ₫ |
| --- | --- | --- | --- | --- |
| Baseline file | 321 | 2,352,560 (2,295,847) | 136,264 | 2,535.2 |
| v2, 20 prompt cases | 20 | 188,550 (135,486) | 7,371 | 271.1 |
| v2, 100 test cases × 3 | 303 | 2,856,669 (2,665,977) | 109,879 | 2,637.5 |
| v1 + C1, changed texts | 15 | 110,019 (107,911) | 7,438 | 131.2 |
| **Whole task** | **659** | **5,507,798 (5,205,221)** | **260,952** | **5,575.0** |

Limit set by the owner: 50,000 ₫. No speech API was called.

## Limits

As in the baseline: synthetic text, one author for cases and prompt, one bank of phrases, no speech errors.
The gain is likely smaller on a physician's own wording.
