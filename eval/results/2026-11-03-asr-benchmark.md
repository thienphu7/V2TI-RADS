# ASR benchmark — 2026-11-03

Local Vietnamese ASR models compared on dictated thyroid-ultrasound reports, to pick the
ASR engine for the Voice2TI-RADS pipeline.

## Setup

| Item | Value |
| --- | --- |
| Hardware | GTX 1650 (4 GB VRAM), 16 GB RAM, Windows 11 |
| Recordings | 44 readings of the synthetic report scripts (`synthetic_all.jsonl`, column `input`), ~34 min, ~10 speakers |
| Reference | The reading scripts themselves, not verbatim transcripts |
| Segmentation | Silero VAD, segments ≤ 20 s, shared by every model (`prepare.py`) |
| Whisper-family decoding | faster-whisper (CTranslate2), `language=vi`, beam 5, no conditioning on previous text, no timestamps |
| Zipformer decoding | sherpa-onnx on CPU, 4 threads, modified beam search (4 paths) |
| Precision | `float16`; large models (1.55B) as `int8_float16` to fit 4 GB |

Code: `eval/asr/` (see `eval/asr/README.md`). Per-file scores and transcripts
(`per_file.csv`) are on the team drive, not in the repository, because they contain the
full scripts.

## Metrics

Before scoring, both reference and hypothesis go through `textnorm.normalize`: lower case,
digits spelled out ("17.5" → "mười bảy chấm năm"), one spelling for "KT", "T4", "1/3",
Roman numerals and TI-RADS, fillers ("ừm", "à") dropped. All rates are micro-averaged over
the 44 recordings.

| Metric | Meaning | Better |
| --- | --- | --- |
| WER | Word error rate: (substitutions + deletions + insertions) / reference words | lower |
| CER | Same, on characters; low CER with high WER means near-misses such as wrong tone marks | lower |
| NumER | Error rate on reference words that are part of numbers (sizes drive the FNA threshold) | lower |
| TermER | Error rate on reference words inside domain terms ("giảm âm", "vi vôi hóa", "thùy phải", …) | lower |
| TR-Acc | Share of TI-RADS values ("tirads 4", "T4") recognised exactly | higher |
| 95% CI | Bootstrap over recordings (1000 resamples) | — |
| RTF | Decoding time / audio duration, excluding model load; 0.25 = 15 s per minute of audio | lower |
| VRAM | Peak GPU memory above the idle baseline (`nvidia-smi`) | lower |
| RAM | Peak resident memory of the benchmark process | lower |
| Load | Model load time in seconds | lower |

## Results

All 14 models ran; none failed or ran out of memory. Sorted by WER.

| Model | Params | Device | Compute | WER | WER 95% CI | CER | NumER | NumER 95% CI | TermER | TR-Acc | RTF | VRAM (MB) | RAM (MB) | Load (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| zipformer-30m-rnnt | 30M | cpu | fp32 | 14.8% | 13.0–16.4% | 8.7% | 4.0% | 2.8–5.3% | 24.8% | 94.4% | 0.031 | 0 | 1083 | 1.8 |
| phowhisper-large | 1.55B | cuda | int8_float16 | 15.2% | 13.3–17.1% | 8.7% | 2.8% | 1.9–3.7% | 23.5% | 97.2% | 0.253 | 1960 | 3425 | 19.3 |
| phowhisper-medium | 769M | cuda | float16 | 17.4% | 15.5–19.2% | 9.8% | 3.8% | 2.7–4.9% | 28.7% | 95.1% | 0.438 | 1832 | 1954 | 7.8 |
| whisper-large-v3 | 1.55B | cuda | int8_float16 | 19.0% | 16.7–21.1% | 11.2% | 4.2% | 2.1–6.6% | 30.8% | 95.8% | 0.215 | 1928 | 3423 | 53.2 |
| whisper-large-v3-turbo | 809M | cuda | float16 | 19.7% | 17.1–22.2% | 12.8% | 7.9% | 5.1–11.0% | 29.1% | 83.1% | 0.426 | 1896 | 1932 | 34.5 |
| phowhisper-small | 244M | cuda | float16 | 21.6% | 19.4–23.6% | 11.9% | 7.3% | 5.6–9.0% | 31.3% | 90.9% | 0.161 | 648 | 940 | 2.5 |
| whisper-large-v2 | 1.55B | cuda | int8_float16 | 21.7% | 18.7–24.6% | 13.5% | 6.0% | 3.7–8.7% | 33.4% | 91.6% | 0.229 | 2952 | 3597 | 59.9 |
| whisper-medium | 769M | cuda | float16 | 22.0% | 19.5–24.4% | 13.1% | 6.9% | 4.4–10.0% | 35.1% | 93.7% | 0.394 | 2408 | 1855 | 25.3 |
| phowhisper-base | 74M | cuda | float16 | 28.8% | 25.2–32.1% | 16.6% | 16.7% | 13.2–20.2% | 36.7% | 78.9% | 0.050 | 264 | 653 | 0.9 |
| phowhisper-tiny | 39M | cuda | float16 | 32.0% | 27.7–36.2% | 18.9% | 15.3% | 11.8–18.8% | 40.1% | 85.2% | 0.031 | 200 | 558 | 0.5 |
| whisper-small | 244M | cuda | float16 | 32.1% | 28.4–36.0% | 19.1% | 12.7% | 8.9–17.0% | 45.5% | 92.3% | 0.155 | 872 | 899 | 13.1 |
| multimed-whisper-small-vi | 244M | cuda | float16 | 33.9% | 30.8–36.8% | 20.4% | 18.4% | 14.8–21.8% | 45.7% | 91.6% | 0.148 | 648 | 885 | 2.9 |
| whisper-base | 74M | cuda | float16 | 52.8% | 47.4–58.2% | 32.7% | 30.1% | 24.3–36.5% | 60.5% | 73.9% | 0.077 | 328 | 661 | 5.8 |
| whisper-tiny | 39M | cuda | float16 | 74.3% | 69.9–78.7% | 40.8% | 71.7% | 66.4–76.7% | 68.3% | 32.4% | 0.043 | 257 | 526 | 2.4 |

## Findings

- **Zipformer-30M and PhoWhisper-large are tied on WER**: their confidence intervals
  overlap almost entirely, so 44 recordings cannot separate them.
- **PhoWhisper-large is best on what the downstream steps depend on**: lowest number error
  (2.8% vs 4.0%), best TI-RADS accuracy (97.2% vs 94.4%) and slightly lower term error.
- **Zipformer-30M is far cheaper**: ~8× faster (RTF 0.031), CPU only, 30M parameters.
- **PhoWhisper beats Whisper at every size**; PhoWhisper-small (21.6%) already matches
  whisper-large-v2.
- **The MultiMed medical fine-tune does not help** (33.9%, slightly worse than base
  whisper-small), likely because its data is general medical conversation, not report
  dictation.
- **whisper-large-v3-turbo is weak on TI-RADS values** (83.1%) and no faster here: the
  GTX 1650 has slow fp16, so fp16 medium/turbo models run slower than int8 large models.
- **Tiny and base models are unusable**: NumER ≥ 15%.
- Remaining term errors are shared by the top models: "thùy" heard as "thủy"/"tùy",
  "tirads" as "thi rát".

## Recommendation

1. **Primary: PhoWhisper-large (`int8_float16`)** — fewest errors on sizes and TI-RADS
   values, ~2 GB VRAM, ~15 s per minute of dictation.
2. **Fallback: Zipformer-30M** — for CPU-only machines or near-real-time feedback, at a
   small accuracy cost.
3. The extraction step should tolerate the remaining term errors (~24%); a domain
   dictionary correction before extraction is worth testing.

## Limitations

- References are the reading scripts: readers' misreads, repeats and restarts count as
  errors for every model alike. Rankings hold, but absolute WER is somewhat inflated.
- 44 recordings of synthetic scripts; real clinical dictation (faster speech, background
  noise, free phrasing) may change the gaps between models.
- Speed and memory figures are specific to the GTX 1650 and this precision setup.

## Reproduce

```bash
python eval/asr/convert.py --models-dir <bench>/models
python eval/asr/prepare.py --audio-dir <audio> --data <synthetic_all.jsonl> --work-dir <bench>/work
python eval/asr/run.py --work-dir <bench>/work --models-dir <bench>/models
python eval/asr/score.py --work-dir <bench>/work --out eval/results/asr
```
