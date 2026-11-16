# Extraction before and after the repeat-merge rule (2026-11-16)

Question: does folding a repeated sentence into the nodule it repeats (PR #40), together with
the voice-profile hook in the extractor (PR #41), change what the app extracts from dictation
that has no intended repeat?

Setup: the transcripts of the round-2 ASR benchmark, cut the way the app cuts them (44
recordings of the synthetic scripts, 25 model variants, plus the reading scripts themselves as a
`script` row: 26 rows, 1,144 recordings in all). Each recording goes through the app's own
steps (`extract` → `merge` → `to_contract`) and is scored against the gold extraction with
the SLM benchmark's `score_case` (`eval/asr/downstream.py`, from the round-2 benchmark work).
No voice profile is used.

- **before**: extractor at `cbde184` (before both PRs).
- **after**: extractor at `4b4e869` (`develop` with both PRs).

## Results

| | before | after |
|---|---|---|
| Summary rows (field accuracy and cases without a critical error, per model) | 26 | 26, all identical |
| Recordings whose list of critical errors changed | – | 16 of 1,144 (1.4%) |
| Recordings that gained or lost their last critical error | – | 0 |

All 16 changes are the same script, `SYN-134`, in 16 model variants. In each, the number of
nodules found in the right lobe drops by one (for example 6 → 5, 5 → 4, 7 → 6) against a gold
of 3: one over-counted nodule is folded into the one before it. The count is still wrong, so
the recording keeps its critical error and no summary figure moves. The `script` row (perfect
ASR) is unchanged.

## Reading

- No regression on dictation without repeats: nothing that was right became wrong.
- This set cannot show the benefit. The synthetic scripts are read once; a physician repeating
  a misheard sentence is covered only by the 12 unit cases added with the rule
  (`backend/tests/unit/domain/test_extraction.py`).
- Not measured: two different nodules described in consecutive sentences with the same
  features and no size on the first. The rule would fold them; the unit cases only cover a
  second nodule that differs or is announced ("nhân thứ hai", "một nhân khác").
