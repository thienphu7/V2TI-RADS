# SLM extraction benchmark — 2026-11-07

## Setup

| Item | Value |
| --- | --- |
| Environment | Private Kaggle jobs with two Tesla T4 GPUs, 15,360 MiB per GPU |
| Ollama | 0.40.15 |
| Handoff revision | `fe2213b77e3dc4bd1694abe4332dd421e7735ad5` |
| Bundle source | `ca35e545713eecd64fa575799fd33d18edbda5f6` (only the handoff document changed between these revisions) |
| Prompt | `onto1.0-3def7143`, structured JSON, thinking disabled |
| Decoding | Temperature 0, seed 0, context 8,192, maximum generated tokens 3,072 |
| Cases | Round 1 used 30 clean cases. Round 2 used 157 clean, 38 PhoWhisper Large and 38 Zipformer 30M RNNT cases per model. |
| Runner time | Round 1 took 4,804.0 s. Round 2 took 11,924.2 s. Setup and model downloads are excluded. |

## Metrics

- `case_ok` is the share of cases without a critical error. The interval is a 95% Wilson interval.
- `json_valid` checks schema compliance. `nodule_size` and `physician_tirads` measure agreement with gold for matched nodules.
- `e2e_tr` compares the rule-engine TR result with gold across reference nodules. `constraint_ok` measures predicted nodules without newly introduced constraint violations.
- `lymph_fna` checks agreement on lymph-node FNA by side. The per-field table scores fields with a non-null gold value.
- p50 and p95 are per-case latency percentiles. Tokens/s measures generation throughput. Size and VRAM are Ollama-reported MiB.

## Results

### Round 1 — clean, 30/157 cases

| Model | Params | Size MiB | case_ok | 95% CI | JSON | Nodule size | Dictated TR | E2E TR | Constraints | p50 s | Tokens/s | VRAM MiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3.5:4b | 4.2B | 3209 | 93.33% | 0.787-0.982 | 100.00% | 90.62% | 96.88% | 93.75% | 100.00% | 8.47 | 49.2 | 3209 |
| qwen3:8b | 8.2B | 6020 | 76.67% | 0.591-0.882 | 100.00% | 75.00% | 81.25% | 81.25% | 77.78% | 15.73 | 24.8 | 6020 |
| ministral-3:3b | 3.8B | 3107 | 73.33% | 0.556-0.858 | 100.00% | 84.38% | 84.38% | 84.38% | 100.00% | 7.57 | 56.5 | 3107 |
| qwen2.5:7b-instruct | 7.6B | 4910 | 70.00% | 0.521-0.833 | 100.00% | 71.88% | 90.62% | 90.62% | 100.00% | 14.06 | 27.8 | 4910 |
| llama3.1:8b | 8.0B | 5676 | 66.67% | 0.488-0.808 | 100.00% | 59.38% | 84.38% | 81.25% | 96.55% | 15.06 | 25.5 | 5676 |
| qwen3:4b | 4.0B | 3698 | 63.33% | 0.455-0.781 | 100.00% | 50.00% | 84.38% | 84.38% | 83.33% | 10.84 | 47.2 | 3698 |
| gemma3:4b | 3.9B | 2901 | 56.67% | 0.392-0.726 | 100.00% | 68.75% | 71.88% | 81.25% | 39.29% | 8.21 | 49.8 | 2901 |
| gemma4:e2b | 4.6B | 369 | 53.33% | 0.361-0.698 | 100.00% | 37.50% | 84.38% | 81.25% | 100.00% | 2.92 | 138.2 | 369 |
| qwen3.5:2b | 1.9B | 2367 | 53.33% | 0.361-0.698 | 100.00% | 50.00% | 78.12% | 71.88% | 73.33% | 5.9 | 68.1 | 2367 |
| qwen3:1.7b | 2.0B | 2140 | 36.67% | 0.219-0.545 | 100.00% | 31.25% | 71.88% | 59.38% | 53.85% | 4.46 | 89.5 | 2140 |
| phi4-mini:latest | 3.8B | 3553 | 30.00% | 0.167-0.479 | 100.00% | 6.25% | 56.25% | 18.75% | 90.91% | 9.26 | 43.8 | 3553 |
| granite4:micro | 3.4B | 2791 | 23.33% | 0.118-0.409 | 100.00% | 15.62% | 71.88% | 40.62% | 65.52% | 9.57 | 58.1 | 2791 |
| llama3.2:3b | 3.2B | 2974 | 20.00% | 0.095-0.373 | 96.67% | 3.12% | 78.12% | 40.62% | 72.00% | 9.74 | 58.2 | 2974 |
| qwen3.5:0.8b | 752.39M | 597 | 10.00% | 0.035-0.256 | 93.33% | 0.00% | 50.00% | 34.38% | 60.00% | 3.19 | 127.3 | 597 |
| llama3.2:1b | 1.2B | 1652 | 0.00% | 0.000-0.114 | 100.00% | 0.00% | 37.50% | 15.62% | 23.08% | 3.25 | 119.7 | 1652 |
| gemma3:1b | 999.89M | 914 | 0.00% | 0.000-0.114 | 100.00% | 0.00% | 34.38% | 28.12% | 52.94% | 3.28 | 123.2 | 914 |

### Round 2 — shortlist

| Model | Layer | n | case_ok | 95% CI | E2E TR | Constraints | Lymph FNA | p50 s | p95 s | VRAM MiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3:8b | asr:phowhisper-large | 38 | 7.89% | 0.027-0.208 | 64.71% | 66.67% | 100.00% | 19.8 | 63.67 | 6020 |
| qwen3:1.7b | asr:phowhisper-large | 38 | 2.63% | 0.005-0.135 | 44.12% | 28.57% | 98.68% | 6.94 | 12.37 | 2140 |
| qwen3.5:4b | asr:phowhisper-large | 38 | 2.63% | 0.005-0.135 | 66.18% | 96.83% | 100.00% | 10.35 | 30.55 | 3209 |
| ministral-3:3b | asr:phowhisper-large | 38 | 0.00% | 0.000-0.092 | 64.71% | 96.55% | 100.00% | 9.42 | 27.25 | 3107 |
| qwen3:8b | asr:zipformer-30m-rnnt | 38 | 13.16% | 0.058-0.273 | 66.18% | 80.33% | 100.00% | 19.42 | 62.2 | 6020 |
| qwen3.5:4b | asr:zipformer-30m-rnnt | 38 | 2.63% | 0.005-0.135 | 64.71% | 96.67% | 100.00% | 10.25 | 30.59 | 3209 |
| qwen3:1.7b | asr:zipformer-30m-rnnt | 38 | 0.00% | 0.000-0.092 | 33.82% | 34.15% | 97.37% | 5.91 | 12.52 | 2140 |
| ministral-3:3b | asr:zipformer-30m-rnnt | 38 | 0.00% | 0.000-0.092 | 57.35% | 98.28% | 100.00% | 9.09 | 29.19 | 3107 |
| qwen3.5:4b | clean | 157 | 80.89% | 0.740-0.863 | 93.59% | 99.56% | 100.00% | 10.0 | 29.54 | 3209 |
| qwen3:8b | clean | 157 | 70.70% | 0.632-0.773 | 84.62% | 94.37% | 100.00% | 19.29 | 59.53 | 6020 |
| ministral-3:3b | clean | 157 | 67.52% | 0.598-0.743 | 84.19% | 99.07% | 100.00% | 8.68 | 23.13 | 3107 |
| qwen3:1.7b | clean | 157 | 31.85% | 0.251-0.395 | 51.28% | 51.35% | 95.86% | 4.76 | 10.3 | 2140 |

### Per-field accuracy — round 2 clean

| Model | segment | composition | predominant | echogenicity | shape | margin | definition | echogenic_foci |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3.5:4b | 96.15% | 95.73% | 98.04% | 98.34% | 98.90% | 97.79% | 98.34% | 95.03% |
| qwen3:8b | 87.61% | 91.03% | 100.00% | 97.79% | 98.90% | 99.45% | 100.00% | 90.06% |
| ministral-3:3b | 89.32% | 90.17% | 98.04% | 92.82% | 95.03% | 95.03% | 96.69% | 86.19% |
| qwen3:1.7b | 70.09% | 71.79% | 90.20% | 56.35% | 79.56% | 82.32% | 87.85% | 59.67% |

### Matched comparison — same 38 cases

Each cell shows passing cases followed by correct end-to-end TR classifications over reference nodules.

| Model | Clean | PhoWhisper | Zipformer |
| --- | --- | --- | --- |
| qwen3.5:4b | 32/38 · 63/68 | 1/38 · 45/68 | 1/38 · 44/68 |
| qwen3:8b | 29/38 · 58/68 | 3/38 · 44/68 | 5/38 · 45/68 |
| ministral-3:3b | 24/38 · 55/68 | 0/38 · 44/68 | 0/38 · 39/68 |
| qwen3:1.7b | 13/38 · 32/68 | 1/38 · 30/68 | 0/38 · 23/68 |

## Findings

- Qwen3.5 4B led clean extraction at 127/157 cases and 93.59% end-to-end TR agreement.
- Qwen3 8B had the highest case pass count on both ASR layers, reaching 3/38 for PhoWhisper and 5/38 for Zipformer. Its ASR p95 latency was 62.20–63.67 s.
- All four models lost case-level accuracy when scored on ASR for the same 38 cases.
- The most frequent critical error categories on the ASR layers were lobe size (286), nodule size (188), physician-dictated ti-rads (113). Counts are model/case/layer rows with at least one error in the category. A row can count in multiple categories.

## Recommendation

Use Qwen3.5 4B as the primary candidate for a physician-reviewed draft from clean or corrected text. Use Ministral 3 3B as the backup candidate for that workflow. Its clean p50 was 8.68 s versus 10.00 s for Qwen3.5 4B, with lower clean case accuracy. Ollama reported 3,209 MiB and 3,107 MiB of VRAM respectively on T4. Confirm fit and latency on the target 4 GB GPU. The ASR case pass rates support retaining physician review of extracted fields before use.

## Limitations

The synthetic dataset derives from three cases and one physician. Only four models were tested on the full clean and ASR layers. Latency and VRAM were measured on Kaggle T4s. The screening subset is included in the full clean scores because its predictions were reused.

## Reproduce

Use the pinned revision, environment and model digests recorded in the result archive. Ollama exposed `phi4-mini` as `phi4-mini:latest` in round 1.

```bash
mapfile -t models < <(uv run python -c 'import json; print(*[m["tag"] for m in json.load(open("eval/llm/models.json"))], sep=chr(10))' | sed 's/^phi4-mini$/phi4-mini:latest/')
uv run python eval/llm/run_benchmark.py --check --models "${models[@]}"
uv run python eval/llm/run_benchmark.py --models "${models[@]}" --layer clean --limit 30
uv run python eval/llm/score.py
# Save the screening summary before extending the predictions.
shortlist=(qwen3.5:4b qwen3:8b ministral-3:3b qwen3:1.7b)
for layer in clean asr:phowhisper-large asr:zipformer-30m-rnnt; do
  uv run python eval/llm/run_benchmark.py --models "${shortlist[@]}" --layer "$layer"
done
uv run python eval/llm/score.py
```
