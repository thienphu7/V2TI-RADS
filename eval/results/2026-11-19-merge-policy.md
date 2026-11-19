# Which source fills the form: rules, LLM, or both? — 2026-11-19

Re-scoring of the oracle study's outputs (`eval/asr/fullstack.py`, PR #66). There are no new model calls: the same 44 synthetic readings, Gipformer 68M + hotwords transcripts and `qwen3.5:4b` answers. The rules are those on `develop` after PRs #64 and #65.

`eval/asr/merge_policy.py` builds each case four ways through the app's own `extract`, `merge_slm`, `merge` and `to_contract`:

| Policy | Meaning |
| --- | --- |
| rules | Rule-based extraction alone. |
| llm | The LLM answer alone (one call on the whole dictation). |
| rules+gaps | The rules first; the LLM only fills what they left empty. This is how the app worked before this change (`slm_first=False`). |
| llm+rules | The LLM decides the nodules (count and order) and most values. A nodule's features and size keep the rule value when the rules read one (`RULES_FIRST`), and the rules fill what the LLM left empty. This is how the app works now (`slm_first=True`). |

## Results

| Policy | Transcript | No critical error | nodule_composition | nodule_echogenicity | nodule_shape | nodule_margin | nodule_echogenic_foci | nodule_size | lobe_size | nodule_count | physician_tirads | e2e_tr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rules | ref | 19/44 | 96% | 93% | 97% | 97% | 93% | 77% | 83% | 95% | 84% | 90% |
| rules | asr | 9/44 | 88% | 82% | 78% | 65% | 55% | 62% | 64% | 81% | 44% | 66% |
| rules | asr+terms | 11/44 | 96% | 95% | 88% | 95% | 95% | 67% | 75% | 88% | 77% | 88% |
| rules | asr+terms+nums | 13/44 | 96% | 95% | 88% | 95% | 95% | 73% | 77% | 89% | 77% | 88% |
| llm | ref | 21/44 | 99% | 92% | 95% | 97% | 90% | 78% | 83% | 93% | 92% | 90% |
| llm | asr | 13/44 | 84% | 78% | 80% | 85% | 83% | 55% | 77% | 88% | 77% | 70% |
| llm | asr+terms | 14/44 | 93% | 90% | 93% | 92% | 90% | 62% | 74% | 88% | 90% | 85% |
| llm | asr+terms+nums | 17/44 | 93% | 90% | 90% | 87% | 87% | 67% | 78% | 91% | 92% | 84% |
| rules+gaps | ref | 19/44 | 96% | 93% | 97% | 97% | 93% | 77% | 83% | 91% | 88% | 90% |
| rules+gaps | asr | 10/44 | 90% | 87% | 92% | 87% | 92% | 66% | 74% | 80% | 75% | 81% |
| rules+gaps | asr+terms | 9/44 | 95% | 93% | 97% | 97% | 98% | 67% | 76% | 83% | 85% | 89% |
| rules+gaps | asr+terms+nums | 11/44 | 96% | 95% | 95% | 95% | 95% | 74% | 78% | 84% | 86% | 89% |
| llm+rules | ref | 21/44 | 99% | 93% | 97% | 97% | 93% | 79% | 83% | 93% | 92% | 93% |
| llm+rules | asr | 13/44 | 85% | 83% | 90% | 88% | 92% | 62% | 77% | 88% | 78% | 77% |
| llm+rules | asr+terms | 12/44 | 95% | 92% | 95% | 95% | 97% | 67% | 74% | 88% | 90% | 89% |
| llm+rules | asr+terms+nums | 17/44 | 96% | 92% | 92% | 92% | 92% | 74% | 78% | 91% | 92% | 89% |

## Reading

- **Today's transcripts (`asr`): 10/44 → 13/44 cases without a critical error.**
  - The gain comes from nodule count (80% → 88%), lobe size (74% → 77%) and the dictated TI-RADS (75% → 78%).
- **Trade-off:**
  - Composition (90% → 85%), echogenicity (87% → 83%), nodule size (66% → 62%) and the computed TI-RADS (81% → 77%) are lower than in the old policy.
  - Where both read the same nodule, the rule values are used. The loss comes from nodules the two sources pair differently: the LLM's nodule list replaces the rules'.
- **Variants tried and rejected:**
  - The LLM's value wins everywhere: same 13/44, but computed TI-RADS only 70% and lower on every feature.
  - Keeping the nodules only the rules heard: duplicate or phantom nodules.
  - The rules also keep the dictated TI-RADS: 12/44.
- **On the reference script (`ref`), the new policy is the best of the four:** 21/44 and 93% computed TI-RADS.
- Sizes remain the main failure (see the oracle report).
