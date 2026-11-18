# Extraction of ASR spellings of TI-RADS and of sizes (2026-11-17)

Question: how much of the extraction loss on ASR transcripts can the rule extractor win back
by reading how ASR models actually write "TI-RADS" and sizes, without changing any model?

Branch `fix/asr-spelling-tirads-and-sizes`, base `develop` 20d4788.

## What changed

- **TI-RADS spellings** (`lexicon.py`, fuzzy rules): one-word forms ("tirap", "tiras",
  "tigras", "tiger"), two-word forms ("tia rách", "tê đát", "tỷ đắt", "thi đáp", "tim rách"),
  Zipformer letter forms ("ts", "tw", "tắt", "tim f") and a bare "t" before the level, plus
  "a"/"á" as the correction word ("tirap ba á bốn"). Collected from the round-1 transcripts
  and the held-out recordings below.
- **A TI-RADS phrase only counts with a whole level 1-5 after it** (`extraction.py`), so
  "tê 4.2" stays a size. Existing bug fixed with it: "ka tê bốn chấm hai" (KT read out) gave
  TR4 and lost the size; "ka tê"/"ca tê" now mean "kích thước" (`text.py`).
- **Sizes** (`text.py`):
  - two digits before a decimal are tens ("hai chín chấm bốn" = 29.4) only when another
    dimension of the same size is 10 mm or more; otherwise 2 and 9.4 as before
    ("KT 3 2 chấm 8" = 3 x 2.8);
  - a size of 1-2 numbers continued on the next utterance with 2 or more numbers is joined
    ("kích thước 4.7 | 4.2 3.8"); a single number after it stays apart (size and volume);
  - rejoining skips a line emptied by an earlier move;
  - "nhân" heard as "nhưng", "ích", "ngày", "nghìn" between numbers ("nhầm" is left alone,
    it is the correction word in "tirads 2 nhầm 3");
  - a filler before the decimal ("chín hờ chấm hai") and "điểm" for "chấm".
- **Every size read through one of these guesses is marked approximate** (`evidence.fuzzy`),
  so the physician sees it was not a plain match. Plainly dictated sizes are unchanged.

## Data

The round-2 transcripts (gipformer1.5, PhoWhisper+glossary) are not on this machine, so this
uses what is:

- **round 1**: the `asr` field of `eval/slm/data/cases.jsonl` (PhoWhisper-large and
  Zipformer-30M, 44 synthetic recordings, 20 s cuts, no biasing);
- **held-out**: Zipformer-30M + hotwords 1.5 on app cuts, 38 recordings
  (`.local/asr-heldout/silero`, local only).

Commands (run once with `develop`'s backend, once with the branch's):

```bash
uv run --all-extras python eval/asr/downstream.py --cases-asr --out <dir>
uv run --all-extras python eval/asr/downstream.py --work-dir .local/asr-heldout/silero --out <dir>
```

## Results

Field accuracy as in `downstream.py` (scored with `eval/slm/score.py`); "no critical" =
recordings without a critical error. The `script` row (reading script, perfect ASR) is
identical before and after on every field: 40/44 no critical, nodule size 70/73,
dictated TI-RADS 68/73.

| Transcript | No critical | Dictated TI-RADS | Nodule size | Computed TR | Nodule count |
| --- | --- | --- | --- | --- | --- |
| PhoWhisper-large (round 1) | 4 → **10** /44 | 18% → **47%** | 40% → **62%** | 47% → 52% | 77% → 77% |
| Zipformer-30M (round 1) | 5 → **8** /44 | 11% → **41%** | 45% → **64%** | 51% → 58% | 82% → 82% |
| Zipformer-30M + hotwords (held-out) | 2 → **5** /38 | 1% → **32%** | 49% → **63%** | 53% → 51% | 66% → 68% |

Feature fields on the held-out set move by a few points both ways (composition 79% → 75%,
echogenicity 71% → 65%, margin 62% → 60%). Checked case by case, the extracted features did
not change except where they became correct:

- three recordings (SYN-001, SYN-062, SYN-134) now have the gold number of nodules (4)
  instead of 5-7: phantom nodules from the conclusion are gone. In SYN-001 the fourth
  nodule's "đồng âm" came only from the conclusion line; its own sentence has "đống âm",
  which no rule reads, so it is now empty;
- SYN-122: nodule 4 composition is now solid, as in gold (was "hỗn hợp" from the conclusion).

The scorer pairs gold and predicted nodules by size, so when sizes become correct the pairs
change and per-field figures move with them.

## Not covered

- gipformer1.5 (the recommended fast engine) and PhoWhisper + glossary: re-run on the
  round-2 transcripts before changing engines.
- A cyst given with one diameter in the 20-39 mm range ("đường kính hai chín chấm bốn")
  still reads as 2 mm: the tens guess needs another dimension of 10 mm or more.
- The tens guess only covers "hai"/"ba" (20-39 mm).
- Misheard "nang" ("nan", "lang", "đang"), "thùy" ("từ trái", "vì phải") and "đồng âm"
  ("đống âm") are lexicon changes for the owner to decide.
