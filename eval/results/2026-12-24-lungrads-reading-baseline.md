# Lung-RADS reading, baseline: prompt v1 as it runs today — 2026-12-24

Question: how well does the LLM read a lung dictation with the prompt and settings in use, before any
change to them? It had never been measured.

## Short answer

1. **9.3 % of the values said or read need an edit** [7.5–11.2]. Over every field of the form, the way
   TI-RADS is reported, it is 1.5 % [1.2–1.8]. The board's target is under 10 %.
2. **The category is right in 82 of 91 cases** [82–95 %], every one of three readings counted. In 9 of 100
   cases it is **too low and nothing on the screen says so**: all are cysts or airway nodules the LLM left out.
3. Four things make up most of the edits: normal pleura, the date of the prior CT, normal heart, cysts.
4. A negation is turned around in 11 of 100 cases [6–19 %], at least once in three readings.
5. Nodules are read well: none missed, none invented, no value on the wrong nodule, every size right.
6. Latency p95 5.2 s, cost 7.8 ₫ a case with a warm prompt cache (about 25 ₫ without).

Written text only: no speech, no physician. These numbers compare prompts; they do not predict real use.

## Setup

- 100 synthetic test cases ([`eval/lungrads`](../lungrads/README.md)), 3 readings each = 300.
- `gpt-6-luna`, effort `low`, standard tier; request `lungrads-2022-onto0.1-draft-v1-f9ec4600`, built by the
  app, on the app's own input text (`slm_input`).
- Answers go through the app's own extraction, engine and checks.
- Intervals are 95 %: bootstrap over cases for edit rates, Wilson for shares of cases.
- The expected categories were worked out by hand from the ACR v2022 table, not taken from the engine.

## Results

| Measure | Result |
| --- | --- |
| Edit rate, values said or read | 9.3 % [7.5–11.2]; by run 10.0 / 9.3 / 8.7 |
| Edit rate, every field of the form | 1.5 % [1.2–1.8] |
| Values right / wrong / missed / invented | 3,099 / 98 / 205 / 16 |
| Nodules missed / invented; values on another nodule | 0 / 0; 0 |
| Category right in all 3 readings | 82 / 91, 90 % [82–95] |
| Same, cases that wait for a physicians' answer (P-1 to P-7) | 7 / 9 [45–94 %] |
| Category too low without a reminder, in any reading | 9 / 100 [5–16 %] |
| Category differs between readings | 3 / 100 [1–8 %] |
| Negation turned around, in any reading | 11 / 100 [6–19 %] |
| Abnormal finding lost, in any reading | 7 / 100 [3–14 %] |
| Answer refused after the retry | 0 / 300 |
| Latency p50 / p95 | 3.8 s / 5.2 s |
| Cost mean / p95 | 7.8 ₫ / 10.9 ₫, 98 % of prompt tokens cached |

The two waiting cases that miss are LRT-59 and LRT-70. There the engine follows a provisional rule (P-5);
the LLM's reading is not what decides them.

### Fields

| Field | Right | Wrong | Missed | Invented |
| --- | --- | --- | --- | --- |
| `pleura.status` | 4 | 4 | 85 | 0 |
| `exam.comparison_date` | 27 | 84 | 0 | 0 |
| `heart.status` | 56 | 1 | 39 | 0 |
| `cyst.type` / `cyst.lobe` | 3 / 3 | 0 | 18 / 18 | 0 |
| `cyst.change` | 0 | 0 | 12 | 0 |
| `airway.nodule` | 94 | 0 | 8 | 2 |
| `exam.pack_years` | 8 | 0 | 7 | 0 |
| `exam.years_since_quit` | 0 | 5 | 1 | 0 |
| `pleura.findings` | 9 | 0 | 0 | 6 |
| `lungs.other_findings` | 18 | 0 | 0 | 4 |
| `aorta.status` | 102 | 0 | 3 | 0 |
| `soft_tissue.status` | 92 | 2 | 2 | 0 |

Every other field has at most 3 errors in 300 readings. `nodule.size`, `nodule.attenuation` and
`nodule.lobe` have none.

Two causes are in the app, not in the model. The number reader hands the LLM "15 tháng 1 5 2026" for
"15 tháng 1 năm 2026", and "8 5" for "8 năm". The prompt also gives no format for dates.

## Spend

| Run | Calls | Prompt tokens (cached) | Output tokens | ₫ |
| --- | --- | --- | --- | --- |
| v1, 20 prompt cases | 20 | 146,576 (131,461) | 8,110 | 180.3 |
| v1, 100 test cases × 3 | 301 | 2,205,984 (2,164,386) | 128,154 | 2,354.9 |
| **Total** | **321** | **2,352,560 (2,295,847)** | **136,264** | **2,535.2** |

Limit set by the owner: 50,000 ₫ for the whole task. List prices of `eval/e2e/prices.json`, checked on the
provider's price page on 2026-12-24; 26,200 ₫ per USD. The provider lists no free quota.

## Limits

- The author of the cases also writes the prompts. The test scores were first opened after the next prompt
  (v2) was committed; it was written from the 20 prompt cases only.
- Both splits use one bank of phrases, so a physician's own wording is not tested.
- No speech errors in the text. No lung recordings exist, and nobody has been named to read them.
- Latency was measured with 16 calls at a time.
