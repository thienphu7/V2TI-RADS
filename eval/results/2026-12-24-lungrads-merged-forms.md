# Lung-RADS reading on the merged forms — 2026-12-24

Question: PR 119 added fields and ISO dates to the `lungrads-2022` form, which changes the prompt. Is prompt
v2 still better than v1? And what categories does the draft `lungrads-2026` form give?
Earlier run, before 119: [2026-12-24-lungrads-prompt-v2.md](2026-12-24-lungrads-prompt-v2.md).
The v2026 scores below predate the follow-up and 4B management corrections. The updated v2026
request and engine need a fresh benchmark before those scores can be applied to them.

## Short answer

1. **v2 is still better and stays in use.** Values needing an edit: 8.0 % with v1, **1.8 %** [1.1–2.8] with
   v2. Paired difference −6.2 points [−8.5, −4.1].
2. **The category is right in 89 of 91 cases**, against 82. One case is too low with no reminder (LRT-56: a cyst
   lost in 2 of 3 readings), against 8.
3. **v2 still does not fix negation**: 10 of 100 cases, 9 with v1. All of v2's are denied emphysema or
   fibrosis read as present. The reminder showed on all 14 such values, and on no right value.
4. **`lungrads-2026` gives an expected category in 83 of 86 cases.** Its field values are **not measured**.

## Setup

The same 100 test texts × 3 readings, `gpt-6-luna`, effort low. Requests: `v1-1886e2f8`, `v2-e5314dec`
(2022) and `v2-7a5bcd8d` (2026). Differences from the earlier run:

- **Gold.** "Chụp lần đầu" now has `exam.follow_up_type` (24 of all 120 cases), and the new description fields of
  an abnormal organ are not scored. Texts and expected categories are unchanged. v1 was therefore read again;
  do not compare these edit rates with the earlier file.
- **Prompt v2.** Three values for the new description fields were added to its examples. One more rule was
  tried on the 20 prompt cases, did not help, and was taken out. Frozen before the test run.
- The test cases are the same as before, so they were no longer new to the author. No error seen on them was
  used to change the prompt.

## `lungrads-2022`

| Measure | v1 | v2 |
| --- | --- | --- |
| Edit rate, values said or read | 8.0 % [6.1–10.0] | **1.8 %** [1.1–2.8] |
| Edit rate, every field of the form | 1.1 % [0.8–1.4] | **0.3 %** [0.2–0.4] |
| Wrong / missed / invented values | 14 / 224 / 43 | 3 / 21 / 39 |
| Category right in all 3 readings, of 91 | 82 [82–95 %] | **89** [92–99 %] |
| Same, waiting for P-1 to P-7, of 9 | 7 | 7 |
| Category too low without a reminder | 8 / 100 [4–15 %] | 1 / 100 [0–5 %] |
| Category differs between readings | 2 / 100 | 2 / 100 |
| Negation turned around, any reading | 9 / 100 [5–16 %] | 10 / 100 [6–17 %] |
| Abnormal finding lost, any reading | 7 / 100 [3–14 %] | 3 / 100 [1–8 %] |
| Readings without a valid answer | 1 / 300 | 1 / 300 |
| Latency p50 / p95 | 4.2 / 6.2 s | 3.7 / 5.7 s |
| Cost mean / p95 | 8.4 / 11.3 ₫ | 9.2 / 14.1 ₫ |

By run, v2: 2.4 / 1.6 / 1.4 %. Not right with v2: LRT-38 (one reading had no valid answer) and LRT-56;
of those waiting for the physicians, LRT-59 and LRT-70.

What v2 gets wrong most: `airway.description` filled in for a normal airway (19), denied findings in
`lungs.other_findings` (14), years since quitting read as 8.5 because the number reader writes "8 năm" as
"8 5" (2 readings).

## `lungrads-2026` (draft, offered nowhere)

Categories only, prompt v2, compared with the expected v2026 column. That column was worked out by hand from
the ACR table and does not come from the engine.

| Cases | Expected category in all 3 readings |
| --- | --- |
| Settled by the case | 83 / 86 [90–99 %] |
| Waiting for a physicians' answer | 4 / 5 |
| Cannot be settled by the case | 9, not scored |

Not right: LRT-49, 56, 90, and LRT-70 among those waiting. Given the gold values instead of a model's, the
engine is right in 84 of 86: the gold does not hold the fields only this form has (pleural contact, tenting,
consolidation, cyst component). For the same reason **its edit rate and negation errors are not measured**,
and there is no comparison with its prompt v1.

## Spend

| Run | Requests | Prompt tokens (cached) | Output tokens | ₫ |
| --- | --- | --- | --- | --- |
| Earlier files | 659 | 5,507,798 (5,205,221) | 260,952 | 5,575.0 |
| 20 prompt cases, four runs | 80 | 865,120 (645,514) | 27,814 | 1,108.9 |
| `lungrads-2022` v2 × 3 | 304 | 3,105,962 (2,906,167) | 112,165 | 2,754.2 |
| `lungrads-2022` v1 × 3 | 343 | 2,416,092 (2,366,889) | 134,991 | 2,517.4 |
| `lungrads-2026` v2 × 3 | 392 | 3,446,897 (3,224,805) | 113,149 | 2,909.0 |
| **Measured** | **1,778** | **15,341,869 (14,348,596)** | **649,071** | **14,864.6** |
| Held for a stopped run | up to 48 | unknown | unknown | 4,136.3 |
| **Counted towards the limit** | | | | **19,000.9** |

Limit set by the owner: 50,000 ₫. The v1 run was stopped halfway to repair the budget ledger. Up to 24 readings
were under way; they may have been billed, so they are counted at their worst case. From then on refused
requests (cost 0) are counted as requests too. No speech API was called.

## Limits

Synthetic text, one author for cases and prompts, one bank of phrases, no speech errors, no recordings.
The numbers compare prompts; they do not predict real use.
