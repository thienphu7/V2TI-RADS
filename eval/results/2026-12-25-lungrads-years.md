# "năm" as a year in the lung dictation — 2026-12-25

Question: the number reader wrote "năm" (year) as 5. What does the LLM read once that is fixed for the forms
other than TI-RADS? Earlier run: [2026-12-24-lungrads-merged-forms.md](2026-12-24-lungrads-merged-forms.md).

## Short answer

1. **Years since quitting are right in 6 of 6 readings**, 4 of 6 before.
2. **Nothing got worse overall.** Edit rate 1.4 % [1.0–1.9], 1.8 % [1.1–2.8] before.
3. Most of that difference is not the fix: one reading without an answer (LRT-38) got one this time, and a
   repeated reading differs by itself.
4. One case is still too low with no reminder: LRT-56, a lost cyst, now in all three readings. It was two of three.

## The fault

| Said | Sent before | Sent now |
| --- | --- | --- |
| đã bỏ thuốc 8 năm | đã bỏ thuốc 8 5 | đã bỏ thuốc 8 năm |
| hút thuốc ba mươi năm | hút thuốc **35** | hút thuốc 30 năm |
| đã bỏ mười năm | đã bỏ **15** | đã bỏ 10 năm |
| tháng một năm hai nghìn không trăm hai mươi sáu | tháng 1 52 nhân không trăm 26 | tháng 1 năm 2026 |

Rows 2 to 4 are numbers spelled out, as some speech models write them. **The 100 cases hold none of these**, so
the measurement below does not cover them; unit tests do.

## Setup

Prompt v2 unchanged (`v2-e5314dec`), `gpt-6-luna`, effort low, 100 test cases × 3. The text changes in 29 test
cases, mostly the date of the prior CT; these 87 readings were asked again, the other 213 are the earlier answers.

## Results, `lungrads-2022`

| Measure | Before | After |
| --- | --- | --- |
| Edit rate, values said or read | 1.8 % [1.1–2.8] | 1.4 % [1.0–1.9] |
| Wrong / missed / invented values | 3 / 21 / 39 | 0 / 11 / 39 |
| `exam.years_since_quit` right | 4 / 6 | 6 / 6 |
| `exam.comparison_date` right | 110 / 111 | 111 / 111 |
| Category right in all 3 readings, of 91 | 89 [92–99 %] | 90 [94–100 %] |
| Same, waiting for P-1 to P-7, of 9 | 7 | 7 |
| Category too low without a reminder | 1 / 100 [0–5 %] | 1 / 100 [0–5 %] |
| Negation turned around, any reading | 10 / 100 | 9 / 100 |
| Readings without a valid answer | 1 / 300 | 0 / 300 |

## Spend

831 ₫ for 87 readings. Counted towards the owner's limit: **19,832 of 50,000 ₫**. No speech API was called.

## Limits

As before: synthetic text, one author, cases already used in three runs. `lungrads-2026` gets the same text and was
not measured again.
