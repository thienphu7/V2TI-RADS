# The SLM decides a nodule's values; the rules keep margin, shape and echogenic foci — 2026-12-02

Decision (owner, 2026-12-02): when the rules and the SLM read a nodule field differently, the SLM's
reading is the one filled in, except margin, shape and echogenic foci: there the rules' reading is
filled in when the rules read one. The other reading stays on the field as its `alternative`, with
the non-blocking `SOURCES_DISAGREE` warning added in 1f7f1e8, and the physician picks. Before this
change the rules kept every nodule feature and the size (`RULES_FIRST`).

The change also fixes two bugs:

- **Nodule pairing.** An SLM nodule that matched no rule nodule used to be compared with the rule
  nodule of the same number. It could then take that other nodule's values and raise a false
  disagreement. Now it is compared with no rule nodule.
- **A negated list of foci.** "không thấy vôi hóa hay nốt tăng âm bên trong" was read as "none"
  plus punctate foci, which adds 3 points. The negation now covers the whole list.
  - This is a grammar rule in `lexicon.py`. The ontology does not change, so the SLM request does not
    change either (`onto1.0-30d177a7`).

## Method

- **Trees.**
  - Three trees: `develop` (d5b3710), `develop` + 1f7f1e8, and `develop` + 1f7f1e8 + this change.
  - Each runs its own `extract`, `merge_slm`, `merge`, `to_contract` and ACR scoring.
  - The intermediate policies were simulated on the second tree by changing `RULES_FIRST` and the
    pairing. The simulation of "rules keep margin + shape" gave the same numbers as the branch code
    at that stage, on all six sets.
- **SLM.** `qwen3.5:4b`, prompt `onto1.0-30d177a7`, temperature 0, seed 0.
  - One set of answers serves every tree. The requests are the same across the trees: 281/281
    fingerprints of model, messages, schema and options match.
  - 15 of 48 replay answers differed from an older stored run. Asked a third time, all 15 came back
    the same as the second run. The conclusions hold with either set.
- **Data.**
  - `eval/slm/data/cases.jsonl`, test split, scored with `develop`'s `eval/slm/score.py` for every
    tree:
    - 157 synthetic scripts;
    - 38 cases with round-1 ASR (PhoWhisper large, Zipformer 30M). Round 1 used an old setup (20 s
      chunks), not the one the app runs now.
  - 16 manual-test recordings of synthetic scripts (2026-12-02, 25 nodules with a level).
    - They were run through the app's two ASR modes and through the script text.
    - They were scored against hand-made gold. The audio and the gold stay local.
  - `PHYS-001`, a physician reading a teaching script (`eval/real`, checked by
    `backend/tests/unit/test_real_cases.py`).
- **Measures.**
  - *Computed TI-RADS*: the level the app computes from the features equals the gold level.
  - *Disagreements*: fields that carry an `alternative`. Each one shows a warning asking the
    physician to choose.
  - *Scoring caveat*: `score.py` pairs the app's nodules with the gold ones within a lobe by size.
    - One misread size can pair two nodules crosswise. Both levels then count as wrong, even when
      each nodule's level is right in the app.
    - The tables use the scorer as it is. A second count pairs the nodules by reading order.
- The comparison harness is a local script and is not part of this change.

| Merge | Meaning |
| --- | --- |
| develop | The SLM decides the nodules. The rules keep every nodule feature and the size when they read one; the other reading is dropped. |
| develop + 1f7f1e8 | Same values. The reading not used is kept as the field's `alternative`, with a warning. |
| + pairing fix only | As above, with the pairing fixed. |
| SLM wins everything | The SLM's value wins for every nodule field; the rules fill gaps. Pairing fixed. |
| SLM wins, rules keep margin + shape | As above, except margin and shape. The owner's first choice, measured before this change. |
| **this change** | As above, except margin, shape and echogenic foci; negated lists of foci fixed. |

## Results

**Eval test split — synthetic scripts (157 cases)**

| Merge | No critical error | Composition | Echogenicity | Shape | Margin | Echogenic foci | Size | Computed TI-RADS | Disagreements |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| develop | 144/157 | 97% | 98% | 99% | 99% | 98% | 95% | 97% | 0 |
| develop + 1f7f1e8 | 144/157 | 97% | 98% | 99% | 99% | 98% | 95% | 97% | 49 |
| + pairing fix only | 144/157 | 97% | 98% | 99% | 99% | 98% | 95% | 97% | 31 |
| SLM wins everything | 142/157 | 96% | 97% | 98% | 98% | 96% | 94% | 95% | 31 |
| SLM wins, rules keep margin + shape | 142/157 | 96% | 97% | 99% | 99% | 96% | 94% | 94% | 31 |
| **this change** | 142/157 | 96% | 97% | 99% | 99% | 98% | 94% | 96% | 31 |

**Eval test split — PhoWhisper large, round 1 (38 cases)**

| Merge | No critical error | Composition | Echogenicity | Shape | Margin | Echogenic foci | Size | Computed TI-RADS | Disagreements |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| develop | 14/38 | 88% | 87% | 93% | 80% | 84% | 75% | 74% | 0 |
| develop + 1f7f1e8 | 14/38 | 88% | 87% | 93% | 80% | 84% | 75% | 74% | 62 |
| + pairing fix only | 13/38 | 90% | 85% | 93% | 80% | 84% | 75% | 72% | 45 |
| SLM wins everything | 14/38 | 85% | 80% | 85% | 76% | 75% | 71% | 59% | 45 |
| SLM wins, rules keep margin + shape | 14/38 | 85% | 80% | 89% | 80% | 75% | 71% | 59% | 45 |
| **this change** | 14/38 | 85% | 80% | 89% | 80% | 84% | 71% | 65% | 45 |

**Eval test split — Zipformer 30M, round 1 (38 cases)**

| Merge | No critical error | Composition | Echogenicity | Shape | Margin | Echogenic foci | Size | Computed TI-RADS | Disagreements |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| develop | 13/38 | 90% | 85% | 89% | 91% | 89% | 72% | 76% | 0 |
| develop + 1f7f1e8 | 13/38 | 90% | 85% | 89% | 91% | 89% | 72% | 76% | 53 |
| + pairing fix only | 13/38 | 88% | 85% | 89% | 91% | 87% | 72% | 78% | 45 |
| SLM wins everything | 14/38 | 85% | 84% | 85% | 85% | 82% | 76% | 76% | 45 |
| SLM wins, rules keep margin + shape | 14/38 | 85% | 84% | 93% | 89% | 82% | 76% | 81% | 45 |
| **this change** | 14/38 | 85% | 84% | 93% | 89% | 87% | 76% | 82% | 45 |

**Computed TI-RADS with nodules paired by reading order instead of size**

| Merge | Scripts | PhoWhisper, round 1 | Zipformer, round 1 |
| --- | --- | --- | --- |
| develop | 97% | 74% | 75% |
| SLM wins, rules keep margin + shape | 94% | 68% | 76% |
| **this change** | 96% | 74% | 76% |

**Manual-test recordings — Gipformer 68M (Nhanh)**

| Merge | Fields right | Wrong | Empty | Missed nodule | Extra nodule | Computed TI-RADS right | Disagreements |
| --- | --- | --- | --- | --- | --- | --- | --- |
| develop | 158/176 | 16 | 2 | 4 | 6 | 18/25 | 0 |
| develop + 1f7f1e8 | 159/176 | 15 | 2 | 4 | 6 | 18/25 | 24 |
| + pairing fix only | 159/176 | 15 | 2 | 4 | 6 | 18/25 | 21 |
| SLM wins everything | 167/176 | 7 | 2 | 4 | 6 | 21/25 | 21 |
| SLM wins, rules keep margin + shape | 168/176 | 6 | 2 | 4 | 6 | 20/25 | 21 |
| **this change** | 168/176 | 6 | 2 | 4 | 6 | 20/25 | 20 |

**Manual-test recordings — PhoWhisper large (Tối ưu)**

| Merge | Fields right | Wrong | Empty | Missed nodule | Extra nodule | Computed TI-RADS right | Disagreements |
| --- | --- | --- | --- | --- | --- | --- | --- |
| develop | 187/208 | 21 | 0 | 0 | 3 | 21/25 | 0 |
| develop + 1f7f1e8 | 188/208 | 20 | 0 | 0 | 3 | 21/25 | 29 |
| + pairing fix only | 188/208 | 20 | 0 | 0 | 3 | 21/25 | 25 |
| SLM wins everything | 201/208 | 7 | 0 | 0 | 3 | 25/25 | 25 |
| SLM wins, rules keep margin + shape | 203/208 | 5 | 0 | 0 | 3 | 25/25 | 25 |
| **this change** | 203/208 | 5 | 0 | 0 | 3 | 25/25 | 24 |

**Manual-test recordings — script text**

| Merge | Fields right | Wrong | Empty | Missed nodule | Extra nodule | Computed TI-RADS right | Disagreements |
| --- | --- | --- | --- | --- | --- | --- | --- |
| develop | 189/201 | 12 | 0 | 1 | 2 | 22/25 | 0 |
| develop + 1f7f1e8 | 191/201 | 10 | 0 | 1 | 2 | 23/25 | 17 |
| + pairing fix only | 191/201 | 10 | 0 | 1 | 2 | 23/25 | 17 |
| SLM wins everything | 195/201 | 6 | 0 | 1 | 2 | 24/25 | 17 |
| SLM wins, rules keep margin + shape | 197/201 | 4 | 0 | 1 | 2 | 24/25 | 17 |
| **this change** | 197/201 | 4 | 0 | 1 | 2 | 24/25 | 16 |

**`PHYS-001`** (computed TI-RADS and critical errors):

| Merge | Result |
| --- | --- |
| develop + 1f7f1e8, + pairing fix only | right |
| SLM wins everything | wrong: margin, shape and the level |
| SLM wins, rules keep margin | wrong: shape and the level |
| SLM wins, rules keep shape | wrong: margin and the level |
| SLM wins, rules keep margin + shape | right |
| **this change** | right |

`develop` does not have this case: it came with 1f7f1e8.

## Reading

- **On the manual-test recordings, this change gets the most fields right.**
  - These recordings are the closest to how the app is used.
  - PhoWhisper (Tối ưu): fields 188 → 203/208, computed TI-RADS 21 → 25/25.
  - Gipformer (Nhanh): fields 159 → 168/176, computed TI-RADS 18 → 20/25. Letting the SLM win
    margin as well gives 21/25.
  - Script text: fields 191 → 197/201, computed TI-RADS 23 → 24/25.
  - The SLM's gains are in two fields:
    - nodule size: PhoWhisper 17 → 22 of 25 nodules, Gipformer 15 → 19 of 21;
    - echogenicity: PhoWhisper 18 → 24 of 24, Gipformer 15 → 18 of 20.
- **On the eval test split, it is close to `develop`.**
  - Scripts: computed TI-RADS 97% → 96%; 144 → 142/157 cases without a critical error.
  - PhoWhisper round 1: computed TI-RADS 74% → 65% as scored, but 74% → 74% with the nodules paired
    by reading order.
    - The gap comes from sizes: the SLM reads a lobe size or a volume as a nodule's size, or moves
      a size to the next nodule.
    - Those stay errors for the physician to correct, with the rules' size offered as the
      alternative.
    - Nodule size on this set: 51 → 48 of 68.
  - Zipformer round 1: computed TI-RADS 76% → 82% (75% → 76% by reading order).
- **Why the rules keep margin, shape and echogenic foci.**
  - The SLM misses negations that the rules handle, more so in garbled ASR text:
    - "không thấy phá vỡ vỏ bao" (no capsule breach);
    - "không cao hơn rộng" (not taller than wide);
    - "không có vi voi hóa" (misheard "vi vôi hóa": no microcalcification);
    - "không kèm đôi sao chổi" (misheard "đuôi": no comet tail).
  - In long dictations, the SLM also moves foci to the neighbouring nodule.
  - Letting the SLM win the foci cost 5 nodules' foci on the scripts and on PhoWhisper round 1, and
    4 on Zipformer round 1. Its one gain on the recordings was the rules' negated-list bug, which
    this change fixes. With the rules keeping the foci, the foci are back to `develop`'s count:
    scripts 178/181, PhoWhisper round 1 46/55.
  - `PHYS-001` needs both margin and shape kept: with either one alone, the level is still wrong.
- **Physician effort.**
  - Which side wins does not change how many fields disagree.
  - The pairing fix removes false disagreements, and the negation fix removes one more:
    PhoWhisper recordings 29 → 24 (1.5 per case), PhoWhisper round 1 62 → 45.
  - A disagreement never blocks finalizing. Hoàn tất confirms the value shown, as for any other
    suggestion.
- **Not measured:** dictation by other physicians, and the current ASR setup on the eval set.
