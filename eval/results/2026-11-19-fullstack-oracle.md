# Is ASR fine-tuning worth it? Oracle-repair study — 2026-11-19

Question: if a domain fine-tune made the ASR right on domain terms and numbers, how much better
would the filled report be, and does that depend on the extractor (rules vs LLM)?

## Short answer

1. **Switching the extractor to one LLM call on the whole dictation (batch) is the largest
   single gain available today**: 3/44 → 13/44 cases without a critical error on the same
   Gipformer transcripts. No ASR work is needed for it.
2. **A perfect ASR would add at most 8 more cases with the LLM (13 → 21/44)**. Repairing only
   terms and numbers, which is what a domain fine-tune targets, recovers half of that (17/44).
   With the rule-based extractor the same repair gives only 3 → 10/44.
3. **The ceiling is low: even the exact reading script, given as spoken words, yields 21/44**
   (LLM) and 19/44 (rules). The SLM benchmark reached 32/38 on the same scripts written with
   digits. Almost all remaining failures are sizes: the spoken form of a size list is ambiguous
   ("năm mươi ba chấm bảy" = 50 and 3.7, or 53.7?) and the number reader does not recover it.
4. **Order of work**: (a) batch + LLM extraction, (b) size and number handling on spoken text,
   (c) ASR fine-tuning. Fine-tuning is worth doing, but its pay-off is capped by (b) until (b)
   is fixed. On real dictation the ASR error rate will be higher than on these synthetic
   recordings, so the fine-tune's share of the gain is likely larger there.

## Setup

| Item | Value |
| --- | --- |
| Recordings | The 44 synthetic readings of the ASR benchmark (one reader, ~34 min) |
| ASR | `gipformer1.5-68m+hotwords1.5`, app cuts (best engine of round 2) |
| Extractors | **rules**: the app's `extract → merge → to_contract`, one input per utterance. **llm**: `qwen3.5:4b` (best of the SLM benchmark) with the SLM benchmark's prompt, schema, few-shot turns and options, one call on the whole dictation |
| Scoring | `eval/slm/score.py` `score_case` against each script's gold; critical error = wrong lobe size, nodule count, nodule size, dictated TI-RADS or lymph-node FNA |
| Hardware | GTX 1650 4 GB, Ollama 0.40.15; LLM call p50 ≈ 1–2 min per case |
| Code | `eval/asr/fullstack.py`; outputs in `eval/results/fullstack/` |

Transcript variants (all aligned in `textnorm`'s spoken form, then put through the app's own
number reader, `app.domain.dictation.text.tokenize`, so every extractor sees digits):

- `ref` — the reading script itself: a perfect ASR (ceiling).
- `asr` — Gipformer output as decoded today.
- `asr+terms` — Gipformer output with every error on a domain term or TI-RADS value replaced by
  the reference words (word alignment with jiwer).
- `asr+terms+nums` — the same, also repairing number errors.

A first run fed the LLM the spoken form directly ("mười một nhân mười một nhân năm tám"). The
LLM then got 2/44 even on the reference, so the spoken form, not the ASR, dominated. The run
was discarded and redone with the number reader in front, as a real pipeline would have it.

## Results

| Extractor | Transcript | WER | No critical error | Compos. | Echo. | Shape | Margin | Foci | Nodule size | Lobe size | Dictated TR | Computed TR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rules | ref | 0.0% | 19/44 | 96% | 93% | 97% | 97% | 93% | 77% | 83% | 84% | 90% |
| rules | asr | 11.9% | 3/44 | 85% | 80% | 78% | 65% | 55% | 53% | 64% | 33% | 66% |
| rules | asr+terms | 4.1% | 9/44 | 93% | 92% | 88% | 95% | 95% | 59% | 74% | 74% | 86% |
| rules | asr+terms+nums | 3.2% | 10/44 | 93% | 92% | 88% | 95% | 95% | 62% | 76% | 74% | 86% |
| **llm** | ref | 0.0% | **21/44** | 99% | 92% | 95% | 97% | 90% | 78% | 83% | 92% | 90% |
| **llm** | asr | 11.9% | **13/44** | 84% | 78% | 80% | 85% | 83% | 55% | 77% | 77% | 70% |
| **llm** | asr+terms | 4.1% | 14/44 | 93% | 90% | 93% | 92% | 90% | 62% | 74% | 90% | 85% |
| **llm** | asr+terms+nums | 3.2% | **17/44** | 93% | 90% | 90% | 87% | 87% | 67% | 78% | 92% | 84% |

Critical errors by kind (count over the 44 cases):

| Extractor | Transcript | Size (lobe or nodule) | Dictated TI-RADS | Nodule count |
| --- | --- | --- | --- | --- |
| rules | ref | 32 | 12 | 4 |
| rules | asr | 66 | 49 | 17 |
| llm | ref | 31 | 6 | 6 |
| llm | asr | 53 | 17 | 11 |
| llm | asr+terms+nums | 43 | 6 | 8 |

LLM, per case (asr → asr+terms+nums → ref): 12 cases pass in all three, 21 fail in all three,
6 pass only with the reference, 3 pass once terms and numbers are repaired, 2 move the other
way. The asr → ref gain is 9 cases gained vs 1 lost (sign test p ≈ 0.02), so the ASR effect is
real; asr → asr+terms+nums alone (4 vs 0) is suggestive, not proven, at n = 44.

## Reading

- **Rules vs LLM.** With today's transcripts the LLM passes 13 cases, the rules 3. The rules
  lose most on the dictated TI-RADS (49 errors: the ~25 ASR spellings of "TI-RADS") and on
  sizes. The LLM reads through those spellings (TI-RADS errors 17, and 6 once terms are right).
- **What a fine-tune can buy.** With the LLM, repairing terms lifts every feature field to
  87–93% and the computed TI-RADS from 70% to 84–85%, but cases without a critical error only go
  13 → 17, because sizes still fail.
- **Sizes are the bottleneck, ASR or not.** 31 of the reference's critical errors are sizes.
  The synthetic scripts read three dimensions and a volume in a row ("13 nhân 11 nhân 50 3 phẩy
  7"); spoken, that becomes "mười ba nhân mười một nhân năm mươi ba chấm bảy", which cannot be
  split back without context. Real physicians may phrase sizes differently: this needs checking
  on real dictation before investing in it.

## Caveats

- Synthetic scripts and a single reader; the domain terms are the ones the hotword list holds.
  Real dictation will have a higher ASR error rate, so these numbers understate the ASR's share.
- The oracle repairs only errors whose reference words are terms or numbers. A fine-tune also
  fixes other words (and may introduce new errors); `asr+terms+nums` is an estimate of a good
  fine-tune, `ref` is its upper bound.
- One LLM (qwen3.5:4b, 4-bit) on a 4 GB GPU; a larger model would likely raise every LLM row.
- n = 44: differences of 1–3 cases are within noise.

## Next steps

1. Batch mode + LLM extraction in the app (after the physician stops), keeping the fast
   streaming transcript for display.
2. Sizes: check how physicians really read sizes on real recordings; then fix the number reader
   (or prompt the LLM with the spoken form and size-reading examples) until `llm ref` approaches
   the 32/38 seen with digit scripts.
3. Collect real dictation (test set first), then fine-tune Gipformer on domain data and
   re-run this study with the fine-tuned model in place of `asr+terms+nums`.
