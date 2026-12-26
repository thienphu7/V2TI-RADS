# Generated cases and mutation testing of the rules — 2026-12-26

Question: do the scoring and reading rules hold for every input, not only for the chosen test cases, and
would the tests notice a broken rule? **No model was called; 0 ₫.** No clinical decision was changed.

## Short answer

- **Scoring: no error found.** All 36,000+ combinations of TI-RADS features, sizes and places agree with a second
  implementation written from ACR 2017 and the department's FNA rules. Every 0.1 mm step of the Lung-RADS
  v2022 size table is in its row.
- **Reading: three kinds of error found and fixed**, below.
- **Benchmark texts: no reading changed.** The rules read the 268 texts of `eval/slm/data/cases.jsonl` as before.

## Errors fixed

| Said | Was read as | Now |
| --- | --- | --- |
| "chưa thấy vi vôi hóa", "không ghi nhận vôi hóa", "không kèm nốt tăng âm" and other wordings of a denial (TI-RADS rules) | The finding **present**: punctate foci add 3 points | Denied |
| The same for a capsule break, a vertical shape and an irregular or lobulated margin | Present in several wordings | Denied |
| "không còn thấy nhân" (TI-RADS rules) | A new nodule | No nodule |
| "chưa loại trừ xơ hóa" (Lung-RADS, check of the LLM's quote) | A denial, so the right value was left out | Stated |
| "bờ không đều … không kèm hạch" (same check) | A denial of the margin | Stated |
| "hai mươi ‖ mốt mm", with a pause at ‖ (both) | 20 | 21 |

The TI-RADS rules fill the draft only when the LLM is off or failed; they also correct the LLM when it reads a denied
finding as present. A bare "không" before a margin stays a correction: "bờ đều à không bờ không đều" is irregular.

## Do the tests notice a broken rule?

One small change at a time (`>=` to `>`, `and` to `or`, a number by one), then the tests of that module:

| Module | Before | After |
| --- | --- | --- |
| TI-RADS scoring | 45 of 56 (80 %) | 52 of 56 (93 %) |
| TI-RADS rule table | 9 of 11 (82 %) | 9 of 11 (82 %) |
| TI-RADS denials (correct the LLM) | 23 of 26 (88 %) | 26 of 26 (100 %) |
| Lung-RADS denials | 70 of 94 (74 %) | 80 of 94 (85 %) |
| Lung-RADS lesions | 93 of 107 (87 %) | 102 of 107 (95 %) |
| Lung-RADS v2022 table | 107 of 127 (84 %) | 121 of 127 (95 %) |
| Lung-RADS v2026 table (draft) | 163 of 235 (69 %) | 213 of 235 (91 %) |
| Lung-RADS exam | 158 of 250 (63 %) | 219 of 250 (88 %) |
| Reading numbers | not measured | 552 of 718 (77 %) |

"Before" for the first three rows is without the generated cases; for the others, with them but without the
tests written for what this run listed. For the last three Lung-RADS rows part of the gain is one existing test
file (`test_exam_completion.py`) that the first run left out. The added tests passed at once, so they found no
error in the scoring; they hold rules that nothing held. Some changes still not noticed alter nothing that can
happen, such as a second check of a condition already met. The rest were not examined one by one; most
are in the number reading.

## Left as it is

- "mười ‖ bốn chấm bốn": 14.4, or 10 and 4.4. Joining was wrong on the benchmark, so the numbers stay apart.
- Above 1 mm a number keeps one decimal when its digits are said one by one: "sáu chấm hai năm" is 6.2 and 5,
  while "sáu chấm hai mươi lăm" is 6.25.
- "không chấm tăng âm" is not read as a denial: "không chấm" starts a decimal. "không có chấm tăng âm" is read.

## Limits

The denials are every finding in 18 wordings, made by a template. How often physicians use each is not known, and
no recording was used. Rules under a P number are held as the code has them; they still wait for the physicians.

## Repeat

```bash
pytest backend/tests/unit/domain -k "properties or pathway or conditions"
python backend/tests/mutation/run.py
```
