# Nodule pairing in the SLM scorer — 2026-12-03

`eval/slm/score.py` pairs each gold nodule with an answer nodule of the same lobe before it
scores per-nodule values. **This change to the scorer moves historical numbers**: every
per-nodule score in an earlier results note was computed with the old pairing.

## What changed

Old: for each gold nodule in reading order, take the free answer nodule with the smallest summed
size difference (another number of dimensions cost `1e6`); reading order only broke ties. One
misread size pulled the nodule onto the wrong partner, and the two nodules then counted as wrong
on every field, the computed TI-RADS included, though the level does not depend on size.

New (`_match`): within a lobe, the least-cost assignment over all pairings that pair as many
nodules as possible. The cost is the sum of

| Part | Cost |
| --- | --- |
| Size | 0 when equal within 0.05 mm; otherwise 0.3 + 0.7 × relative gap (Σ\|a−b\| / Σmax), at most 1 |
| Missing size dimension | +0.25 per dimension (2 vs 3 dimensions compares the best-fitting two); a size against none: 0.5 |
| Segment | +0.5 when both name a segment and they differ |
| Reading order | +1 per two pairs that cross reading order; 0.01 per step of index distance breaks ties |

A wrong size costs at most 1, as much as one crossing, so it can no longer swap two nodules. A
model that lists nodules in another order is still paired right when sizes or segments disagree
with reading order by more than that. The scored features are not part of the cost: pairing on
them would reward the answers being scored. `nodule_size` stays its own metric, computed on the
new pairs. Nodule count, phantom and dropped counts, lobe size, lymph and JSON scores do not
change (the number of pairs per lobe is the same as before).

Unit tests: `backend/tests/unit/test_eval_tools.py` (misread size, 2 vs 3 dimensions, missed
nodule, extra nodule, nodules listed in another order, exact sizes against misread segments).

## Re-score: `develop` and PR #84

Test split, the tree's own `extract → merge_slm → merge → to_contract`, scored against the
gold of each case. Same stored `qwen3.5:4b` answers for both trees, no new model calls.
`develop` = `d5b3710`, PR #84 (`feat/slm-decides-nodule-values`) = `207e4f3`.

| Tree | Transcript | n cases / nodules | No critical error | Computed TR (`e2e_tr`) | Dictated TR | Nodule size | Wrong values |
| --- | --- | --- | --- | --- | --- | --- | --- |
| develop | script | 157 / 234 | 144 → 144 | 226 → 227 | 225 → 226 | 223 → 227 | 18 → 8 |
| develop | PhoWhisper r1 | 38 / 68 | 14 → 14 | 50 → 50 | 56 → 57 | 51 → 52 | 73 → 66 |
| develop | Zipformer r1 | 38 / 68 | 13 → 13 | 52 → 54 | 50 → 56 | 49 → 49 | 71 → 61 |
| PR #84 | script | 157 / 234 | 142 → 142 | 225 → 226 | 225 → 226 | 221 → 225 | 25 → 15 |
| PR #84 | PhoWhisper r1 | 38 / 68 | 14 → 14 | **44 → 52** | 51 → 59 | 48 → 50 | 91 → 68 |
| PR #84 | Zipformer r1 | 38 / 68 | 14 → 14 | 56 → 56 | 54 → 57 | 52 → 51 | 64 → 60 |

Old → new pairing. "Wrong values" is the count behind the `wrong` rate (filled slots with
another value than the gold).

- The 6-nodule PhoWhisper gap between PR #84 (44/68) and `develop` (50/68) was the scorer: with
  the new pairing PR #84 is at 52/68 and `develop` at 50/68. SYN-063, SYN-066 and SYN-070 (the
  crosswise pairs) and SYN-130 (a greedy pick that the optimal assignment undoes) account for it.
- Only one case scores lower under the new pairing: SYN-070 on Zipformer (computed TR −2 on
  `develop`, −1 on PR #84). ASR dropped "thùy" before the right-lobe size, so the app made a nodule of the
  lobe size (8.5×14×24 mm), and the merge put that size and the true nodules' features together
  differently in each tree. Size and reading order disagree by 0.02 of cost; no pairing that does
  not look at the scored features gets both trees right. It is counted wrong, not hidden.

## Earlier numbers that change

Every per-nodule number below was scored with the old pairing; re-running the same outputs with
this scorer gives the new value. The scores that move are `case_ok` / "no critical error" (it
includes nodule size and dictated TI-RADS per pair), `nodule_size`, `physician_tirads` /
dictated TR, `e2e_tr` / computed TR, `constraint_ok`, the per-feature accuracies
(`nodule_composition` … `nodule_echogenic_foci`) and the slot rates (`unsupported`, `wrong`,
`omitted`, `slot_precision`, `slot_recall`), plus `dropped_rule` in the merge-policy study.

| Note | Affected tables |
| --- | --- |
| `2026-11-07-slm-benchmark.md` | round 1 and round 2 model tables, the matched 38-case comparison, critical-error counts |
| `2026-11-15-asr-benchmark-round2.md` | downstream report-field table (nodule size, TR dictated/computed, features, no critical error) |
| `2026-11-16-repeat-merge-extraction.md` | field accuracy before/after |
| `2026-11-17-asr-spelling-extraction.md` | no critical, dictated TI-RADS, nodule size, computed TR |
| `2026-11-19-fullstack-oracle.md` | extractor × transcript field table |
| `2026-11-19-gipformer-bug-gap.md` | report-field rows (computed/dictated TR, nodule size, composition, no critical) |
| `2026-11-19-merge-policy.md` | the policy × transcript table and `dropped_rule` |

The raw outputs of those notes are off the repo and were not re-scored here, so their exact new
values are not known. Two stored runs could be re-scored (`qwen3.5:4b` and `qwen3.5:9b`, clean
layer, 30 cases, prompt `onto1.0`; not the exact runs published on 2026-11-07): nodule size went
30/32 → 31/32 in both, wrong values 6 → 4 and 3 → 1, and case_ok, dictated TR and computed TR did
not change. Expect the clean-script numbers to move by a nodule or two and the ASR numbers more,
since misread sizes are where the old pairing went wrong. Conclusions comparing two policies or
trees on ASR transcripts by size-sensitive pairing should be re-checked before they are reused.
