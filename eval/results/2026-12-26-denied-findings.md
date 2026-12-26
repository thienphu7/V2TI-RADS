# Denied findings left out of the draft — 2026-12-26

Question: when the LLM reads a denied finding as present, does the check catch it, and does it take away right
values? Stored answers of earlier runs, replayed through the new code. **No model was called; 0 ₫.**

The figures below predate the review fixes for mixed positive and negative clauses and ambiguous
nodule matches. Those fixes are covered by regression tests.

## Short answer

| Stored answers of `gpt-6-luna` | Readings | Wrong values caught | Right values taken away | Denied, still in the draft |
| --- | --- | --- | --- | --- |
| Lung-RADS 2022, prompt v2, 100 test cases × 3 | 300 | 13 | 0 | 0 |
| TI-RADS, clean text | 157 | 8 | 0 | 0 |
| TI-RADS, text of several speech engines | 223 | 6 | 0 | 2 |
| Lung-RADS 2026 (draft form), older request | 211 | 5 | 0 | 4 |

- **Lung-RADS 2022:** all 13 are emphysema or fibrosis. Edit rate 1.4 % [1.0–1.9] → 1.1 % [0.6–1.5]; negation turned
  around in 9 → 0 of 100 cases; right values (3,448) and categories unchanged.
- **TI-RADS:** all are "không có vi vôi hóa" read as punctate foci. Of the other models in the benchmark, two
  made the mistake: `gpt-5.6-luna` (6 caught) and `qwen3.5:4b` (4 caught); no right value was taken away.
- **Golden files:** unchanged for both systems.

## What it does not catch

- **A quote cut before the negation.** All 4 of `lungrads-2026` quote "dày kẽ" where "không có đông đặc hay dày kẽ"
  was said. Looking further would mean reading the dictation, which ADR 0012 rules out.
- **TI-RADS nodules without a unique match by side and size.** The rules' words may then be about another
  nodule. Without the original size condition the 2 left were caught, and one right coarse calcification
  was lost (SYN-130).
- TI-RADS findings other than echogenic foci, a capsule break and a vertical shape. The last two are covered by
  unit tests only: no stored case denies them.

## Limits

Synthetic text by one author, already used in earlier runs. The size condition was added after seeing the speech
engine texts, so that row is not an independent test. The speech texts come from engines the app does not all use.
The `lungrads-2026` answers belong to an earlier request of that form (`v2-7a5bcd8d`); 87 of 300 readings have no
stored answer for today's text and 2 had no usable answer.

## Repeat

```bash
python eval/lungrads/lung_run.py --split test --repeats 3 --version v2 --cached
python backend/tests/golden/make_tirads_golden.py
python backend/tests/golden/make_lungrads_golden.py
```

The TI-RADS rows come from `eval/results/slm/predictions/` and `eval/results/e2e/grid-gpt-6-luna/` (not in git),
merged with `sole=True` and compared with the gold of `eval/slm/data/cases.jsonl`.
