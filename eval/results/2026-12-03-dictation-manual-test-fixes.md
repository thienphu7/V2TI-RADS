# Rule fixes from the 2026-12-02 manual test — 2026-12-03

Question: do the rule fixes for the misreadings seen in the 2026-12-02 manual test help on those
recordings without costing anything on the eval set?

Branch `fix/dictation-manual-test-findings`, base `develop` d5b3710.

## What changed

All of these are owner decisions of 2026-12-02 about what a phrase means.

- **Spoken self-correction of a size.** "kích thước 12.4 à không 14.2 nhân 11.6", "10.8 khoan
  nói đúng bờ ngoài là 11.2 nhân 13.6": the size said after the correction word replaces the one
  just said.
  - This applies only when nothing else was matched between the two sizes.
  - It never applies with fewer dimensions than the size it replaces.
  - A plain "không" stays a negation.
- **"một" alone is an article**, as in "một số vùng" or "một hạch", not a 1 mm size. With a unit
  or a size keyword, it is still a size.
- **A third without its place word** ("một phần ba giới", where the ASR lost or misheard the
  place) is never a size. With its place word, the longer rule still places the nodule.
- **Two digits read before a decimal with no other dimension** are one number in the tens:
  "đường kính hai chín phẩy bốn" is 29.4.
  - Among small dimensions they stay two numbers: "KT ba hai chấm tám hai chấm chín" is
    3 × 2.8 × 2.9.
- **A comet tail inside a cyst.** "chấm tăng âm kèm (xảo ảnh) đuôi sao chổi (lớn)" is the
  comet-tail artifact alone. It is neither punctate foci nor the cyst's echogenicity, even when
  an utterance boundary cuts the phrase.
  - Also covered: the ASR forms "chấn động" for "chấm", and "xào ảnh" / "sảo ảnh" for
    "xảo ảnh".
- `docs/CONVENTIONS.md` now states that a TI-RADS level heard in the dictation is a suggestion
  until it is confirmed.

## Method

- **Harness.** A local harness (`cmp_score.py`, not part of this change) runs each tree's own
  code: `extract`, `merge_slm`, `merge`, `to_contract` and ACR scoring.
  - Trees: `develop` d5b3710 and this branch.
  - Policies: the rules alone, and the app's merge with the stored `qwen3.5:4b` answers (the same
    answers for both trees).
- **Eval set.** The `eval/slm/data/cases.jsonl` test split, scored with `develop`'s
  `eval/slm/score.py`:
  - 157 synthetic scripts;
  - 38 cases each with round-1 PhoWhisper-large and Zipformer-30M.
- **Recordings.** 16 manual-test recordings of synthetic scripts (2026-12-02), run through the
  app's two ASR modes and through the script text. They were scored against hand-made gold. The
  audio and the gold stay local.

## Results

**Eval test split:** every number is the same on both trees, for the rules alone and for the
app's merge, on all three sets (scripts, PhoWhisper round 1, Zipformer round 1).

**Manual-test recordings: fields right / wrong**

| Set | Policy | develop | this branch |
| --- | --- | --- | --- |
| Gipformer (Nhanh) | rules alone | 136 / 18 | 138 / 13 |
| Gipformer (Nhanh) | app merge | 158 / 16 | 160 / 14 |
| PhoWhisper (Tối ưu) | rules alone | 143 / 17 | 148 / 12 |
| PhoWhisper (Tối ưu) | app merge | 187 / 21 | 193 / 15 |
| Script text | rules alone | 151 / 12 | 159 / 10 |
| Script text | app merge | 189 / 12 | 191 / 10 |

- **Nodule size**, app merge: Gipformer 15 → 17 of 21, PhoWhisper 17 → 20 of 25, script text
  20 → 22 of 24.
- **Echogenicity**, app merge, PhoWhisper: 18 → 21 of 24. These are the comet-tail cysts.
- **Gipformer, rules alone:** 3 more fields are empty and 5 fewer are wrong. In the app merge, the
  SLM fills them.

## Not measured

- Dictation by other physicians.
- The current ASR setup on the eval set.
