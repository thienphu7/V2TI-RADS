# Which source fills the form: rules, LLM, or both? — 2026-11-19

Re-scoring of the oracle study's outputs (`eval/asr/fullstack.py`, PR #66). There are no new model calls: the same 44 synthetic readings, Gipformer 68M + hotwords transcripts and `qwen3.5:4b` answers.

`eval/asr/merge_policy.py` builds each case four ways through the app's own `extract`, `merge_slm`, `merge` and `to_contract`:

| Policy | Meaning |
| --- | --- |
| rules | Rule-based extraction alone. |
| llm | The LLM answer alone (one call on the whole dictation). |
| rules+gaps | The rules first; the LLM only fills what they left empty. This is how the app worked before this change (`slm_first=False`). |
| llm+rules | The LLM first, nodules in its order; the rules fill what it left empty, and a nodule both read keeps the rules' anchor. This is how the app works now (`slm_first=True`). |

## Results

| Policy | Transcript | No critical error | nodule_composition | nodule_echogenicity | nodule_shape | nodule_margin | nodule_echogenic_foci | nodule_size | lobe_size | nodule_count | physician_tirads | e2e_tr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rules | ref | 19/44 | 96% | 93% | 97% | 97% | 93% | 77% | 83% | 95% | 84% | 90% |
| rules | asr | 3/44 | 85% | 80% | 78% | 65% | 55% | 53% | 64% | 81% | 33% | 66% |
| rules | asr+terms | 9/44 | 93% | 92% | 88% | 95% | 95% | 59% | 74% | 88% | 74% | 86% |
| rules | asr+terms+nums | 10/44 | 93% | 92% | 88% | 95% | 95% | 62% | 76% | 89% | 74% | 86% |
| llm | ref | 21/44 | 99% | 92% | 95% | 97% | 90% | 78% | 83% | 93% | 92% | 90% |
| llm | asr | 13/44 | 84% | 78% | 80% | 85% | 83% | 55% | 77% | 88% | 77% | 70% |
| llm | asr+terms | 14/44 | 93% | 90% | 93% | 92% | 90% | 62% | 74% | 88% | 90% | 85% |
| llm | asr+terms+nums | 17/44 | 93% | 90% | 90% | 87% | 87% | 67% | 78% | 91% | 92% | 84% |
| rules+gaps | ref | 19/44 | 96% | 93% | 97% | 97% | 93% | 77% | 83% | 91% | 88% | 90% |
| rules+gaps | asr | 8/44 | 88% | 83% | 92% | 87% | 92% | 58% | 74% | 80% | 75% | 79% |
| rules+gaps | asr+terms | 7/44 | 92% | 90% | 97% | 97% | 98% | 59% | 75% | 83% | 82% | 88% |
| rules+gaps | asr+terms+nums | 8/44 | 93% | 92% | 95% | 95% | 95% | 63% | 77% | 84% | 84% | 88% |
| llm+rules | ref | 21/44 | 99% | 92% | 95% | 97% | 90% | 78% | 83% | 93% | 92% | 90% |
| llm+rules | asr | 13/44 | 84% | 80% | 82% | 87% | 85% | 55% | 77% | 88% | 77% | 70% |
| llm+rules | asr+terms | 14/44 | 93% | 90% | 93% | 92% | 90% | 62% | 74% | 88% | 90% | 85% |
| llm+rules | asr+terms+nums | 17/44 | 93% | 90% | 90% | 87% | 87% | 67% | 78% | 91% | 92% | 84% |

## Reading

- **On today's transcripts (`asr`), the new policy passes 13/44 cases without a critical error.** The old policy passed 8/44 and the rules alone 3/44.
  - Every feature field is equal to or better than the LLM alone: echogenicity, shape, margin and foci each gain +2 points, because the rules fill values the LLM left empty.
- **Two other policies were tried and rejected.**
  - LLM first while keeping the nodules only the rules heard: 10/44. Nodule count fell from 88% to 80% because of duplicate or phantom nodules.
  - Keeping the rules' nodule numbering: field scores fell because nodules were reordered.
- **On the reference script (`ref`) the new policy equals the LLM alone (21/44).** The rules' 19/44 shows they no longer cost anything once the LLM answers.
- Sizes are still the main failure (see the oracle report); this change does not address them.
