# ASR benchmark, round 2 — 2026-11-15

Question: does any newer local Vietnamese ASR model beat the current pair on accuracy for the
TI-RADS vocabulary, latency or footprint?

- **Fast engine (CPU):** Zipformer-30M-RNNT-6000h, sherpa-onnx.
- **Accurate engine (GPU):** PhoWhisper-large, faster-whisper `int8_float16`.

Round 1: `2026-11-03-asr-benchmark.md`. Biasing: `2026-11-08-asr-biasing.md`.

## Short answer

1. **Fast engine: replace Zipformer-30M with gipformer1.5-68M** (`g-group-ai-lab/gipformer1.5-68M-rnnt`,
   MIT). It is the best model in either round. Its gains over Zipformer-30M are outside the
   bootstrap noise. It keeps the same CPU cost and runs in the app's existing Zipformer adapter
   unchanged.
2. **Accurate engine: no new GPU model beats PhoWhisper-large.** gipformer1.5 on CPU has lower
   WER and NumER than PhoWhisper-large, with or without the glossary prompt. Only on medical
   terms does prompted PhoWhisper still win (TermER 15.3% vs 20.6%). Keep PhoWhisper-large for
   now; whether the GPU engine is still needed is a product decision (see Recommendation).
3. **Licence.** The current fast engine, `hynt/Zipformer-30M-RNNT-6000h`, is **CC BY-NC-ND 4.0**
   (non-commercial). So are hynt's ZipFormer-150M and MOSS-Vietnamese (CC BY-NC-SA). None of
   them can ship in a hospital product without a separate licence from the author.
4. **The extraction step loses more than the ASR does.** Even with the best transcript, only
   11/44 dictations come out without a critical error once the dictated TI-RADS value is set
   aside. With the reading script itself, 42/44 do. Most of the loss comes from how the
   extractor reads ASR spellings of "TI-RADS" and of sizes.

## Setup

| Item | Value |
| --- | --- |
| Hardware | GTX 1650 (4 GB VRAM, no bf16 units), 16 GB RAM, Windows 11 |
| Recordings | Same 44 readings as round 1 (~34 min, synthetic scripts), same references |
| Cuts | **20 s cuts**: round-1 Silero segments ≤ 20 s (`work`). **App cuts**: the app's own VAD, 278 utterances ≤ 12 s, median ~7 s (`work-app`, from `segment_app.py`) |
| Baselines | PhoWhisper-large and Zipformer-30M re-run in the same session |
| Whisper family | faster-whisper, `language=vi`, beam 5, no timestamps (as round 1) |
| Transducers | sherpa-onnx, CPU, 4 threads, `modified_beam_search`, 4 paths (as round 1) |
| PyTorch models | Greedy decoding, the reference setup of each model; separate venv (README) |
| Biasing rows | App cuts only: transducers `hotwords1.5`, Whisper `glossary_prev`, Qwen3-ASR glossary as context, MOSS hotword hint in its instruction (lists from `backend/app/adapters/asr/biasing.py`) |
| No LM | No external language model for any model (same as round 1) |

**Environment drift check.** Both baselines reproduce round 1 exactly on accuracy (20 s cuts:
Zipformer 14.8% / PhoWhisper 15.2% WER; app cuts: 16.6% / 19.5%, as in the biasing report).
PhoWhisper's RTF is unchanged (0.253 → 0.260). Zipformer's CPU RTF on 20 s cuts is higher this
time (0.031 → 0.042; on app cuts it is 0.034 in both). CPU timings move with background load,
so compare CPU speeds within this round only.

Code: `eval/asr/` (`download.py`, `models.py` round-2 entries, `run.py`, `torch_models.py`,
`score.py`, `downstream.py`; see `eval/asr/README.md`). Raw outputs: `eval/results/asr-round2/`
(20 s cuts) and `eval/results/asr-round2-app/` (app cuts): `summary.csv/json`, `per_file.csv`,
`downstream_summary.csv`, `downstream_per_case.csv`. These files are git-ignored like round 1's.
Transcripts with per-utterance timings: `<bench>/work-r2/hyp/`, `<bench>/work-app-r2/hyp/`.

## Candidates

Every model card was read before download. Licence and size were checked first. 11 models
(13 configurations) were downloaded, ~11 GB in all, plus a 2.4 GB CUDA torch wheel. Pinned
revisions are in `eval/asr/download.py`.

| Model | Params | Licence | Vietnamese data | Stack | VRAM (meas.) | Why included / note |
| --- | --- | --- | --- | --- | --- | --- |
| hynt/MOSS-Transcribe-Diarize-Vietnamese-6000h | 0.9B (Whisper enc. + Qwen3 0.6B) | **CC BY-NC-SA 4.0** | 6000 h public | transformers remote code | 2.2 GB (bf16) | Required |
| OpenMOSS-Team/MOSS-Transcribe-Diarize | 0.9B | Apache-2.0 | multilingual (won MLC-SLM 2026 incl. vi) | same | 2.2 GB | Commercial-friendly base of the above |
| VietASR ZipFormer-68M (`csukuangfj/sherpa-onnx-zipformer-vi-2025-04-20` = `zzasdf/viet_iter3_pseudo_label`) | 68M | Apache-2.0 | ~70k h, pseudo-labelled | sherpa-onnx | CPU | Required; fp32 + int8 |
| g-group-ai-lab/gipformer1.5-68M-rnnt | 68M | MIT | not stated; same BPE vocabulary as VietASR | sherpa-onnx | CPU | Card claims best WER on VietMed/MultiMED; fp32 + int8 |
| hynt/ZipFormer-150M-CR-CTC-RNNT-6000h | 153M | **CC BY-NC-ND 4.0** | 6000 h | sherpa-onnx | CPU | Bigger sibling of the current engine (reference only) |
| khanhld/chunkformer-rnnt-large-vie | 113M | CC BY 4.0 | 3000 h | chunkformer (torch) | 0.8 GB | ICASSP 2025, long-form |
| Qwen/Qwen3-ASR-0.6B (`-hf` export) | 0.9B total | Apache-2.0 | multilingual (vi listed) | transformers 5.22 | 2.2 GB (fp16) | Small LLM-based ASR |
| erax-ai/EraX-WoW-Turbo-V1.1-CT2 | 809M | MIT | ~1000 h, 11 languages | faster-whisper | 1.1 GB (int8) | Vietnamese large-v3-turbo fine-tune |
| Qualcomm-AI-Research/PhoASR-whisper-small | 244M | BSD-3-Clause-Clear | not stated | faster-whisper (converted) | 0.6 GB | Newer PhoWhisper-small-class model |
| nvidia/parakeet-ctc-0.6b-Vietnamese (ONNX export `OpenVoiceOS/...-onnx`) | 600M | NVIDIA Open Model Licence | 2000 h | onnx-asr, CPU | CPU | NVIDIA's original repo is gated (2-3 day approval) |

Excluded: Qwen3-ASR-1.7B (> 1B, ~3.4 GB fp16); ChunkFormer-CTC-large (CC BY-NC; the RNNT
version is newer); wav2vec2-base-vi-250h (CC BY-NC, 2022, weaker on the gipformer card);
w2v-BERT 2.0 Common Voice fine-tunes (small data); suzii/vi-whisper-large-v3-turbo (no licence);
hynt Zipformer-30M streaming (same family as the current engine; utterance decoding does not
need streaming); distil-whisper-vi (tiny community checkpoints).

**Install / run failures and the one workaround each:**

- **MOSS** (both): in fp16 it writes only "!!!!…" (fp16 overflow; it was trained in bf16).
  bf16 works on the GTX 1650 through emulation: 2.2 GB VRAM, RTF 0.44-0.72.
- **Parakeet ONNX:** runs, but the community export drops every digit and some accented
  letters ("Th phải kích thước nhân nhân"). The fp32 export does the same, so int8 is not the
  cause. This most likely means the export's vocabulary does not match the model, so its
  numbers say nothing about the original NeMo model, which needs gated access.
- **Qwen3-ASR:** the `qwen-asr` package pins transformers 4.57, which cannot share a venv with
  MOSS (5.22). The Transformers-native `-hf` checkpoint was used instead.
- **ChunkFormer:** its pip package depends on DeepSpeed, which does not build on Windows.
  Installed with `--no-deps` plus its runtime dependencies.

## Results: 20 s cuts (round-1 protocol)

Sorted by WER. Latency columns: seconds to decode one ≤ 20 s segment (p50/p95), and the
whole recording. Metrics are as in round 1.

| Model | Device | Compute | WER | WER 95% CI | CER | NumER | TermER | TR-Acc | RTF | p50 seg (s) | p95 seg (s) | VRAM (MB) | RAM (MB) | Load (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **gipformer1.5-68m** | cpu | fp32 | **11.6%** | 10.2–13.0% | **6.9%** | **1.5%** | **22.4%** | **98.6%** | 0.038 | 0.70 | 0.92 | 0 | 1791 | 1.6 |
| gipformer1.5-68m | cpu | int8 | 13.3% | 11.7–14.9% | 8.3% | 1.3% | 23.4% | 98.6% | 0.040 | 0.73 | 1.01 | 0 | 1457 | 1.7 |
| vietasr-zipformer-68m | cpu | fp32 | 13.6% | 12.2–15.0% | 9.7% | 2.7% | 25.6% | 90.1% | 0.047 | 0.80 | 1.28 | 0 | 1783 | 1.6 |
| vietasr-zipformer-68m | cpu | int8 | 13.8% | 12.4–15.2% | 9.8% | 2.8% | 25.8% | 90.1% | 0.036 | 0.64 | 0.98 | 0 | 1456 | 2.4 |
| zipformer-30m-rnnt *(baseline)* | cpu | fp32 | 14.8% | 13.0–16.4% | 8.7% | 4.0% | 24.8% | 94.4% | 0.042 | 0.77 | 1.13 | 0 | 1065 | 2.8 |
| phowhisper-large *(baseline)* | cuda | int8_float16 | 15.2% | 13.3–17.1% | 8.7% | 2.8% | 23.5% | 97.2% | 0.260 | 4.56 | 5.65 | 2017 | 3063 | 21.5 |
| zipformer-150m | cpu | fp32 | 17.3% | 15.5–19.1% | 14.2% | 20.4% | 18.6% | 89.4% | 0.054 | 1.00 | 1.39 | 0 | 2119 | 2.9 |
| zipformer-150m | cpu | int8 | 18.3% | 16.6–19.8% | 14.8% | 22.1% | 19.4% | 88.0% | 0.058 | 0.93 | 1.80 | 0 | 1555 | 2.5 |
| moss-vi-6000h | cuda | bf16 | 19.8% | 17.2–22.2% | 10.5% | 3.9% | 30.8% | 98.6% | 0.440 | 7.89 | 9.79 | 2174 | 3349 | 6.7 |
| moss-base | cuda | bf16 | 21.8% | 19.3–23.9% | 11.8% | 5.1% | 35.1% | 95.8% | 0.537 | 8.86 | 14.74 | 2178 | 3378 | 5.4 |
| phoasr-whisper-small | cuda | float16 | 22.1% | 19.1–25.0% | 14.6% | 9.9% | 31.6% | 90.1% | 0.152 | 2.66 | 3.31 | 648 | 834 | 2.4 |
| erax-wow-turbo | cuda | int8_float16 | 23.4% | 20.6–26.1% | 15.9% | 11.2% | 32.9% | 84.5% | 0.115 | 1.99 | 2.17 | 1064 | 2100 | 10.2 |
| qwen3-asr-0.6b | cuda | float16 | 23.9% | 21.4–26.1% | 14.5% | 14.1% | 35.9% | 95.1% | 0.285 | 5.15 | 6.64 | 2178 | 3363 | 7.0 |
| chunkformer-rnnt-large | cuda | float32 | 28.7% | 25.5–32.0% | 23.9% | 33.2% | 30.4% | 67.6% | 0.044 | 0.83 | 0.96 | 805 | 1521 | 79.6 |
| parakeet-ctc-0.6b-vi (broken export) | cpu | int8 | 45.1% | 40.1–50.0% | 32.5% | 48.3% | 48.5% | 63.4% | 0.208 | 3.90 | 4.54 | 0 | 1533 | 6.3 |

Whole-file latency: decoding a 2-minute recording takes about 4-5 s with the transducers,
~31 s with PhoWhisper-large and ~53 s with MOSS (RTF × duration; per-recording seconds are in
the transcript files).

**Paired bootstrap over recordings** (1000 resamples; difference in error-rate points, 95% CI):

| Comparison | WER | NumER | TermER |
| --- | --- | --- | --- |
| gipformer1.5 − Zipformer-30M (20 s) | −3.2 [−4.1, −2.2] | −2.5 [−3.4, −1.5] | −2.4 [−4.0, −0.7] |
| gipformer1.5 − PhoWhisper-large (20 s) | −3.6 [−4.7, −2.5] | −1.2 [−2.1, −0.4] | −1.1 [−3.0, +0.8] |
| gipformer1.5 − Zipformer-30M (app cuts) | −3.2 [−4.2, −2.1] | −2.7 [−3.7, −1.6] | −2.8 [−4.3, −1.2] |
| gipformer1.5+hw − Zipformer-30M+hw (app cuts) | −2.3 [−3.4, −1.2] | −2.8 [−3.8, −1.7] | −1.2 [−2.9, +0.6] |
| gipformer1.5+hw − PhoWhisper-large+glossary_prev (app cuts) | −1.9 [−3.2, −0.5] | −4.6 [−7.5, −2.1] | **+5.3 [+3.5, +7.0]** |
| gipformer1.5 int8 − fp32 (app cuts) | +1.4 [+1.0, +1.9] | −0.2 [−0.6, +0.1] | +1.2 [+0.2, +2.1] |
| VietASR-68M − Zipformer-30M (app cuts) | −1.1 [−2.4, +0.3] | −1.4 [−2.4, −0.2] | +1.4 [−0.9, +3.5] |
| MOSS-vi − PhoWhisper-large (20 s) | +4.5 [+3.1, +6.2] | +1.1 [−0.1, +2.6] | +7.3 [+5.1, +9.6] |

## Results: app cuts (utterance level, ≤ 12 s) with biasing

This is how the app decodes. Latency is per utterance: what the physician waits for after
stopping to speak.

| Model | Device | Compute | WER | WER 95% CI | NumER | TermER | TR-Acc | Ins | TermFP | Copy | Noise clips with text | RTF | p50 utt (s) | p95 utt (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **gipformer1.5-68m+hotwords1.5** | cpu | fp32 | **11.9%** | 10.2–13.6% | **2.8%** | 20.6% | 95.8% | 0.9% | 0.7% | 0 | 2/17 | 0.045 | 0.36 | 0.55 |
| gipformer1.5-68m | cpu | fp32 | 13.4% | 11.9–15.1% | 2.8% | 24.4% | 95.8% | 0.9% | 0.7% | 0 | 2/17 | 0.037 | 0.29 | 0.46 |
| vietasr-zipformer-68m+hotwords1.5 | cpu | fp32 | 13.6% | 11.9–15.4% | 4.2% | 23.4% | 87.3% | 0.9% | 0.6% | 1 | 2/17 | 0.045 | 0.35 | 0.56 |
| phowhisper-large+glossary_prev *(app today)* | cuda | int8_float16 | 13.7% | 11.5–16.0% | 7.4% | **15.3%** | 93.0% | 2.6% | 0.7% | 0 | 17/17 | 0.468 | 3.38 | 4.80 |
| zipformer-30m-rnnt+hotwords1.5 *(app today)* | cpu | fp32 | 14.2% | 12.1–16.2% | 5.6% | 21.7% | 89.4% | 1.8% | 0.6% | 0 | 17/17 | 0.038 | 0.28 | 0.48 |
| gipformer1.5-68m | cpu | int8 | 14.9% | 13.3–16.5% | 2.5% | 25.6% | 97.9% | 1.9% | 0.6% | 0 | 6/17 | 0.033 | 0.25 | 0.45 |
| vietasr-zipformer-68m | cpu | fp32 | 15.5% | 14.0–17.0% | 4.1% | 28.6% | 90.1% | 0.9% | 0.6% | 0 | 2/17 | 0.037 | 0.29 | 0.46 |
| vietasr-zipformer-68m | cpu | int8 | 15.8% | 14.3–17.3% | 4.3% | 28.9% | 89.4% | 1.0% | 0.7% | 0 | 2/17 | 0.034 | 0.25 | 0.44 |
| zipformer-30m-rnnt | cpu | fp32 | 16.6% | 14.4–18.7% | 5.5% | 27.2% | 90.1% | 1.9% | 0.3% | 0 | 17/17 | 0.034 | 0.26 | 0.48 |
| zipformer-150m+hotwords1.5 | cpu | fp32 | 18.3% | 16.3–20.1% | 20.1% | 20.3% | 88.7% | 0.9% | 0.3% | 0 | 17/17 | 0.057 | 0.46 | 0.69 |
| zipformer-150m | cpu | fp32 | 18.9% | 17.0–20.7% | 19.8% | 22.0% | 87.3% | 1.0% | 0.3% | 0 | 17/17 | 0.046 | 0.38 | 0.55 |
| phowhisper-large | cuda | int8_float16 | 19.5% | 16.9–22.0% | 7.7% | 26.8% | 89.4% | 3.3% | 0.1% | 0 | 17/17 | 0.384 | 2.79 | 3.83 |
| zipformer-150m | cpu | int8 | 19.7% | 17.7–21.6% | 20.6% | 23.1% | 88.7% | 1.0% | 0.3% | 0 | 17/17 | 0.040 | 0.31 | 0.49 |
| qwen3-asr-0.6b+glossary | cuda | float16 | 24.9% | 18.1–32.3% | 17.6% | 15.0% | 90.1% | 8.7% | **13.7%** | **15** | 17/17 | 0.377 | 2.75 | 4.58 |
| qwen3-asr-0.6b | cuda | float16 | 25.1% | 22.0–27.9% | 14.4% | 36.9% | 94.4% | 2.2% | 0.1% | 0 | 17/17 | 0.302 | 2.30 | 4.05 |
| phoasr-whisper-small | cuda | float16 | 25.1% | 22.4–28.0% | 14.3% | 32.4% | 78.9% | 3.3% | 0.7% | 0 | 17/17 | 0.234 | 1.68 | 2.33 |
| moss-vi-6000h+plain | cuda | bf16 | 25.6% | 20.4–32.2% | 4.9% | 35.0% | 95.8% | 5.9% | 1.0% | 0 | 9/17 | 0.622 | 4.32 | 7.82 |
| moss-vi-6000h+hotwords | cuda | bf16 | 26.7% | 16.4–39.1% | 11.2% | 15.4% | 88.7% | 12.1% | **24.4%** | **17** | 17/17 | 0.674 | 4.65 | 7.02 |
| moss-base | cuda | bf16 | 26.7% | 22.3–31.0% | 10.9% | 39.1% | 88.7% | 2.4% | 0.6% | 0 | 14/17 | 0.719 | 4.92 | 9.05 |
| moss-vi-6000h | cuda | bf16 | 28.3% | 20.0–42.2% | 7.0% | 35.1% | 94.4% | 7.8% | 0.6% | 0 | 2/17 | 0.620 | 4.48 | 6.50 |
| chunkformer-rnnt-large | cuda | float32 | 31.4% | 28.5–34.7% | 40.0% | 29.0% | 53.5% | 1.1% | 0.5% | 0 | 1/17 | 0.048 | 0.39 | 0.57 |
| erax-wow-turbo | cuda | int8_float16 | 31.8% | 25.7–37.7% | 19.1% | 33.1% | 80.3% | 7.2% | 0.5% | 0 | 16/17 | 0.279 | 1.84 | 3.20 |
| parakeet-ctc-0.6b-vi (broken export) | cpu | int8 | 53.3% | 49.9–56.9% | 66.1% | 49.4% | 50.7% | 0.7% | 0.2% | 0 | 7/17 | 0.171 | 1.32 | 2.13 |
| phoasr-whisper-small+glossary_prev | cuda | float16 | 97.2% | — | 98.7% | 96.3% | 0.7% | — | — | 0 | 17/17 | 0.199 | 1.43 | 1.54 |
| erax-wow-turbo+glossary_prev | cuda | int8_float16 | 100% | — | 100% | 100% | 0% | — | — | 0 | 17/17 | 0.285 | 2.07 | 2.25 |

VRAM on app cuts matches the 20 s table: PhoWhisper-large 1.95-2.27 GB, EraX 1.1 GB,
PhoASR-small 0.65-0.9 GB, Qwen3-ASR and MOSS ~2.2 GB. For the PyTorch models, VRAM on app cuts
was misread (the CUDA cache of the previous model raised the baseline). `run.py` now frees it
between models, and the 20 s figures are the correct ones.

## Downstream: report fields after the app's extraction

`downstream.py` feeds each model's utterances (app cuts) to the app's rule-based extraction
(`extract` → `merge` → `to_contract`). It scores the result with the SLM benchmark's
`score_case` against the gold of the same script. Accuracy is per field: 73 nodules (60 with
echogenicity/shape/margin/foci in gold) and 88 lobes. "TR (dictated)" is the TI-RADS level the
physician read out. "TR (computed)" is the ACR level the project's scorer computes from the
extracted features. A critical error is a wrong lobe size, nodule count, nodule size, dictated
TI-RADS or lymph-node FNA call. The `script` row runs the reading script itself through the
same steps: it is the ceiling with perfect ASR.

| Transcript (app cuts) | No critical error | … ignoring dictated TR | Comp. | Echo. | Shape | Margin | Foci | Nodule size | Lobe size | TR (dictated) | TR (computed) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| script (ceiling) | 40/44 | 42/44 | 96% | 100% | 100% | 100% | 100% | 96% | 100% | 93% | 96% |
| **gipformer1.5-68m+hotwords1.5** | 3/44 | **11/44** | **85%** | **85%** | **82%** | 68% | 57% | **60%** | **64%** | 15% | **68%** |
| gipformer1.5-68m | 5/44 | 11/44 | 84% | 78% | 78% | 67% | 52% | 60% | 64% | 12% | 66% |
| zipformer-30m-rnnt+hotwords1.5 *(app today)* | 6/44 | 10/44 | 73% | 72% | 72% | 62% | 65% | 45% | 61% | 4% | 55% |
| phowhisper-large+glossary_prev *(app today)* | **7/44** | 10/44 | 75% | 65% | 63% | **72%** | 47% | 41% | 62% | 25% | 52% |
| vietasr-zipformer-68m+hotwords1.5 | 2/44 | — | 75% | 72% | 32% | 63% | 58% | 52% | 44% | 21% | 63% |
| zipformer-30m-rnnt | 4/44 | 7/44 | 73% | 68% | 68% | 55% | 55% | 44% | 56% | 4% | 51% |
| phowhisper-large | 4/44 | 7/44 | 63% | 63% | 50% | 53% | 30% | 36% | 49% | 8% | 42% |
| moss-vi-6000h | 2/44 | 6/44 | 66% | 63% | 33% | 57% | 38% | 34% | 61% | 11% | 34% |
| qwen3-asr-0.6b | 3/44 | 3/44 | 56% | 47% | 53% | 42% | 43% | 7% | 41% | 4% | 26% |
| qwen3-asr-0.6b+glossary | 4/44 | — | 77% | 58% | 72% | 68% | 65% | 12% | 65% | 34% | 42% |
| moss-vi-6000h+hotwords | 5/44 | — | 64% | 67% | 58% | 55% | 57% | 33% | 49% | 32% | 38% |
| zipformer-150m+hotwords1.5 | 3/44 | — | 77% | 58% | 77% | 57% | 58% | 3% | 58% | 7% | 49% |
| chunkformer-rnnt-large | 0/44 | — | 75% | 58% | 60% | 40% | 43% | 7% | 27% | 4% | 45% |
| erax-wow-turbo | 4/44 | — | 47% | 40% | 27% | 33% | 30% | 14% | 39% | 8% | 30% |

All rows, both cuts: `eval/results/asr-round2*/downstream_summary.csv`. The 20 s cuts give the
same ranking (gipformer1.5: 68% computed TR, 68% nodule size; Zipformer-30M: 53% / 49%;
PhoWhisper-large: 49% / 45%). Lymph-node fields have only 4 gold cases and are not compared.

- gipformer1.5 leads on most feature fields and on the computed TI-RADS level (68% vs 55%
  for today's fast engine and 52% for today's accurate engine). With 73 nodules, a 13-point gap
  is suggestive, not proven.
- **Dictated TI-RADS is extracted for at most 34% of nodules from any model, vs 93% from the
  script.** The models do hear the level (TR-Acc 89-98% after `textnorm`), but they spell
  "TI-RADS" in ~25 ways ("ti rát", "tirat", "tiras", "tia rát", "tirap", "tiros", "tít rát",
  "triát", "tia rách", "ti rét", "thì rát", "tê năm" …). `textnorm` folds these spellings into
  one form, but the extractor does not. This, not the ASR, is the largest single loss.
- Sizes are the second loss: one wrong digit or a missed "chấm" makes the whole nodule size
  wrong. Even the best model gets 60% of nodule sizes right, vs 96% from the script.

## Combined leaderboard (round 1 + round 2, 20 s cuts)

Round-1 rows are from `eval/results/asr/summary.csv`. The two baselines were re-run with
identical WER, NumER and TermER.

| # | Model | Round | Params | Device | WER | NumER | TermER | TR-Acc | RTF | VRAM (MB) | Licence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | gipformer1.5-68m | 2 | 68M | cpu | 11.6% | 1.5% | 22.4% | 98.6% | 0.038 | 0 | MIT |
| 2 | gipformer1.5-68m-int8 | 2 | 68M | cpu | 13.3% | 1.3% | 23.4% | 98.6% | 0.040 | 0 | MIT |
| 3 | vietasr-zipformer-68m | 2 | 68M | cpu | 13.6% | 2.7% | 25.6% | 90.1% | 0.047 | 0 | Apache-2.0 |
| 4 | vietasr-zipformer-68m-int8 | 2 | 68M | cpu | 13.8% | 2.8% | 25.8% | 90.1% | 0.036 | 0 | Apache-2.0 |
| 5 | zipformer-30m-rnnt | 1 | 30M | cpu | 14.8% | 4.0% | 24.8% | 94.4% | 0.031 | 0 | CC BY-NC-ND |
| 6 | phowhisper-large | 1 | 1.55B | cuda | 15.2% | 2.8% | 23.5% | 97.2% | 0.253 | 1960 | BSD-3-Clause |
| 7 | zipformer-150m | 2 | 153M | cpu | 17.3% | 20.4% | 18.6% | 89.4% | 0.054 | 0 | CC BY-NC-ND |
| 8 | phowhisper-medium | 1 | 769M | cuda | 17.4% | 3.8% | 28.7% | 95.1% | 0.438 | 1832 | BSD-3-Clause |
| 9 | zipformer-150m-int8 | 2 | 153M | cpu | 18.3% | 22.1% | 19.4% | 88.0% | 0.058 | 0 | CC BY-NC-ND |
| 10 | whisper-large-v3 | 1 | 1.55B | cuda | 19.0% | 4.2% | 30.8% | 95.8% | 0.215 | 1928 | MIT |
| 11 | whisper-large-v3-turbo | 1 | 809M | cuda | 19.7% | 7.9% | 29.1% | 83.1% | 0.426 | 1896 | MIT |
| 12 | moss-vi-6000h | 2 | 0.9B | cuda | 19.8% | 3.9% | 30.8% | 98.6% | 0.440 | 2174 | CC BY-NC-SA |
| 13 | phowhisper-small | 1 | 244M | cuda | 21.6% | 7.2% | 31.3% | 90.8% | 0.161 | 648 | BSD-3-Clause |
| 14 | whisper-large-v2 | 1 | 1.55B | cuda | 21.7% | 6.0% | 33.4% | 91.5% | 0.229 | 2952 | MIT |
| 15 | moss-base | 2 | 0.9B | cuda | 21.8% | 5.1% | 35.1% | 95.8% | 0.537 | 2178 | Apache-2.0 |
| 16 | whisper-medium | 1 | 769M | cuda | 22.0% | 6.9% | 35.1% | 93.7% | 0.394 | 2408 | MIT |
| 17 | phoasr-whisper-small | 2 | 244M | cuda | 22.1% | 9.9% | 31.6% | 90.1% | 0.152 | 648 | BSD-3-Clause-Clear |
| 18 | erax-wow-turbo | 2 | 809M | cuda | 23.4% | 11.2% | 32.9% | 84.5% | 0.115 | 1064 | MIT |
| 19 | qwen3-asr-0.6b | 2 | 0.9B | cuda | 23.9% | 14.1% | 35.9% | 95.1% | 0.285 | 2178 | Apache-2.0 |
| 20 | chunkformer-rnnt-large | 2 | 113M | cuda | 28.7% | 33.2% | 30.4% | 67.6% | 0.044 | 805 | CC BY 4.0 |
| 21 | phowhisper-base | 1 | 74M | cuda | 28.8% | 16.7% | 36.7% | 78.9% | 0.050 | 264 | BSD-3-Clause |
| 22 | phowhisper-tiny | 1 | 39M | cuda | 32.0% | 15.3% | 40.1% | 85.2% | 0.031 | 200 | BSD-3-Clause |
| 23 | whisper-small | 1 | 244M | cuda | 32.1% | 12.7% | 45.5% | 92.2% | 0.155 | 872 | MIT |
| 24 | multimed-whisper-small-vi | 1 | 244M | cuda | 33.9% | 18.4% | 45.7% | 91.5% | 0.148 | 648 | MIT |
| 25 | parakeet-ctc-0.6b-vi (broken export) | 2 | 600M | cpu | 45.1% | 48.3% | 48.5% | 63.4% | 0.208 | 0 | NVIDIA Open Model |
| 26 | whisper-base | 1 | 74M | cuda | 52.8% | 30.1% | 60.5% | 73.9% | 0.077 | 328 | MIT |
| 27 | whisper-tiny | 1 | 39M | cuda | 74.3% | 71.7% | 68.3% | 32.4% | 0.043 | 257 | MIT |

## Pareto front: accuracy vs latency (app cuts, per-utterance p50)

A configuration is on the front when no other configuration on the same device class is both
more accurate (WER) and faster.

**Fast / CPU:**

| On the front | WER | NumER | p50 utt | RTF |
| --- | --- | --- | --- | --- |
| gipformer1.5-68m int8 | 14.9% | 2.5% | 0.25 s | 0.033 |
| zipformer-30m-rnnt+hotwords1.5 (today) | 14.2% | 5.6% | 0.28 s | 0.038 |
| gipformer1.5-68m | 13.4% | 2.8% | 0.29 s | 0.037 |
| **gipformer1.5-68m+hotwords1.5** | **11.9%** | 2.8% | 0.36 s | 0.045 |

Today's engine stays on the front only by being 10 ms faster than gipformer1.5 without
hotwords, while it makes twice as many number errors. Every other CPU configuration, including
all VietASR and ZipFormer-150M rows, is dominated. In practice the front is gipformer1.5, with
hotwords costing ~70 ms per utterance.

**Accurate / GPU:**

| On the front | WER | TermER | p50 utt | RTF | VRAM |
| --- | --- | --- | --- | --- | --- |
| chunkformer-rnnt-large | 31.4% | 29.0% | 0.39 s | 0.048 | 0.8 GB |
| phoasr-whisper-small | 25.1% | 32.4% | 1.68 s | 0.234 | 0.6 GB |
| phowhisper-large | 19.5% | 26.8% | 2.79 s | 0.384 | 2.0 GB |
| phowhisper-large+glossary_prev (today) | 13.7% | 15.3% | 3.38 s | 0.468 | 2.3 GB |

On the GPU, PhoWhisper-large with its prompt is the only usable point. The cheaper points on
the front have 1.4-2.3× its WER. EraX, Qwen3-ASR and both MOSS models are dominated. **Every GPU configuration is dominated on WER and NumER by gipformer1.5 on the
CPU.** Only on TermER does prompted PhoWhisper still win (15.3% vs 20.6%).

## Failure examples

Medical terms (app cuts; counts are occurrences in all 44 transcripts):

| Reference | Heard as | Who |
| --- | --- | --- |
| thùy phải / trái | "thì / thủy / tùy phải" (105-146×) | every model; PhoWhisper + glossary halves it (42×) |
| TI-RADS 4 / T5 | "ti rát", "tirat", "tiras", "tia rách", "tirap", "tiros", "triát", "tẹ bốn" … | every model; the main cause of the downstream TR loss |
| rất giảm âm | "đất giảm âm" | transducers, PhoWhisper (unprompted) |
| đặc | "đặt" (4-17×) | every model except PhoWhisper + glossary |
| song song | "song" (one word dropped) | VietASR-68M only, systematically; gipformer1.5 fixed it → VietASR's shape accuracy 8% vs 78% |
| hạch | "hạt" (10×) | VietASR-68M only |
| vi vôi hóa | "vi voi hoá", "vi phôi hóa" | PhoWhisper, ChunkFormer |
| nhu mô | "nghi mô", "nhú mô" | MOSS |

Numbers:

- **ZipFormer-150M drops "chấm"** (the decimal point): "4 chấm 2" becomes "bốn hai" and
  "11 nhân 11" becomes "mười một x mười một". NumER is 20%, nodule sizes are 3-5% correct. Its
  training text was normalised differently. This rules it out despite the best unbiased TermER
  of the transducers.
- **Qwen3-ASR and ChunkFormer** also lose "chấm" in many places (NumER 14% / 33-40%).
- EraX writes digits with mixed separators ("4.2 2,7 5.2 0.03"). On the short app cuts it
  falls from 23.4% to 31.8% WER and inserts text (Ins 7.2%).

Hallucination and biasing:

- **Qwen3-ASR + glossary copies the glossary into the transcript** (15 segments): "bờ đều, bờ đa
  cung, bờ tua gai, giới hạn rõ. Trục song song, trục vuông góc với bề mặt da. Vi vôi hóa, vôi
  hóa thô …". TermFP is 13.7%: findings the physician never said. **Unsafe.**
- **MOSS + hotword hint** does the same (17 segments, TermFP 24%) and inserts negated
  findings ("trục song song, không vuông góc"). **Unsafe.**
- **EraX and PhoASR-small with the Whisper prompt** output nothing (EraX: empty strings) or
  garbage ("Tuy", "ĐỐẳ."). These fine-tunes were not trained with prompts.
- MOSS without hints inserts text on short app cuts (Ins 7.8%; WER 28.3% vs 19.8% on 20 s cuts).
  It also adds punctuation and colons ("Thuỳ phải: kích thước …"), which the extractor
  tolerates.
- **No speech (17 clips):** gipformer1.5 and VietASR write text on 2/17 clips (8-9 words in
  all). Zipformer-30M writes on 17/17 and PhoWhisper-large on 17/17 (238-270 words of invented
  sentences). This is a real robustness gain for the fast engine.

Diarization (MOSS): the single-speaker dictation always came out as `[S01]`. With timestamps
and speaker labels, MOSS-vi took 4.48 s per utterance (p50). With the speaker-only prompt
("plain") it took 4.32 s, so timestamps add only ~4%. Most of MOSS's cost is the bf16
emulation on this GPU, not the diarization. Accuracy on short cuts did not improve without
timestamps (25.6% vs 28.3%, CIs overlap).

## Findings

- **gipformer1.5-68M is the best model in either round.** On the round-1 protocol it has
  11.6% WER and 1.5% NumER, vs 14.8% / 4.0% for Zipformer-30M and 15.2% / 2.8% for
  PhoWhisper-large. Its TI-RADS accuracy is 98.6%. It runs on CPU at the same speed as today's
  engine (RTF ~0.04, ~0.3 s per utterance) with 1.0-1.8 GB RAM. Its gains over Zipformer-30M
  hold on both cuts and with hotwords (paired bootstrap CIs exclude 0).
- **VietASR-68M** (70k h, Apache-2.0) is on par with Zipformer-30M. It is slightly better on
  numbers, but it drops repeated words ("song song") and hears "hạch" as "hạt", which costs it
  the shape and lymph-node fields downstream. gipformer1.5 shares its BPE vocabulary and looks
  like a fine-tune of it that fixed both.
- **int8** saves ~0.2 GB RAM and ~10% latency but costs 1.4-1.7 WER points on gipformer1.5.
  Not worth it at 0.3 s per utterance.
- **The required MOSS-Transcribe-Diarize-Vietnamese is not a fit:** worse than PhoWhisper-large
  (+4.5 WER, +7.3 TermER), 2× slower, needs bf16 that this GPU emulates, non-commercial
  licence, and unsafe with hotwords. Its base model (Apache-2.0) is worse still.
- **LLM-style and other GPU models** (Qwen3-ASR-0.6B, EraX turbo, PhoASR-small, ChunkFormer)
  are all worse than PhoWhisper-large and worse than every transducer on numbers.
- **The extraction step loses more accuracy than the ASR does.** With perfect text the
  extractor clears 40/44 cases. With the best ASR text it clears 5/44 (11/44 ignoring the
  dictated TI-RADS value).

## Recommendation

**Fast engine (CPU): replace Zipformer-30M with gipformer1.5-68M (fp32, hotwords 1.5).**

- Evidence: on app cuts, WER 14.2% → 11.9%, NumER 5.6% → 2.8%, TR-Acc 89% → 96%. Computed
  TI-RADS downstream 55% → 68%. No-speech hallucination drops from 17/17 to 2/17 clips.
- Cost: +70 ms per utterance (0.28 → 0.36 s p50), 0.6-1.8 GB RAM.
- Licence: MIT, instead of CC BY-NC-ND.
- Integration needs no new adapter. `ZipformerAsrEngine` (`backend/app/adapters/asr/zipformer.py`)
  loads it as is: point `V2T_ASR_ZIPFORMER_DIR` at the folder. This was checked: the app adapter
  reproduces the benchmark transcripts token for token, hotwords included. Two small follow-ups
  in the app:
  1. Make `ZipformerAsrEngine.name` come from configuration or the model folder, not the
     hard-coded `"zipformer-30m-rnnt"`, so status and audit show the model in use. For example,
     add a `name` argument to `__init__`, filled from a new `asr_zipformer_name` setting.
  2. Re-tune the hotword score for gipformer1.5: 1.5 was tuned on Zipformer-30M. Done on
     2026-11-16; the app now uses score 2 (see "Hotword score for gipformer1.5" below).

**Accurate engine (GPU): keep PhoWhisper-large + glossary_prev.** No round-2 GPU model beats
it. Its only remaining advantage over gipformer1.5 is medical-term accuracy (TermER 15.3% vs
20.6%, CI excludes 0). On words overall, numbers and no-speech robustness gipformer1.5 is
better, and it is ~10× faster with no GPU. Whether a GPU engine is still worth 2.3 GB VRAM and
~3.4 s per utterance is a product decision for the team. Two points bear on it:

- Downstream, the two engines are close: 7/44 vs 3/44 cases without a critical error, and 10 vs
  11 ignoring dictated TR; PhoWhisper is better on margin, gipformer1.5 on sizes and computed TR.
- The term gap may close more cheaply on the text side. The next point applies to both
  engines.

**Biggest lever, outside the ASR:** let the extractor accept the ASR spellings of "TI-RADS"
listed above (and "thì/thủy phải" for "thùy phải"). The tolerant forms belong in the ontology,
so the app and the benchmarks change together. Dictated TI-RADS extraction is at most 34% from
any model vs 93% from the script, and every engine gains from fixing it.

**Do not adopt** MOSS (either), ZipFormer-150M, Qwen3-ASR, EraX, PhoASR-small, ChunkFormer or
the Parakeet export. Never enable prompt/hotword biasing on Qwen3-ASR or MOSS: both copy the
term list into the report.

## Hotword score for gipformer1.5 (follow-up, 2026-11-16)

The hotword score 1.5 was tuned on Zipformer-30M (`2026-11-08-asr-biasing.md`). Once the app
switched to gipformer1.5-68M (ADR 0010), the score was swept from 0.5 to 4 on both cuts. The
hotword list was the same, from `backend/app/adapters/asr/biasing.py`, and the decoding settings
were otherwise unchanged. The rule was the one used in round 1: take the highest score that
leaves numbers and TI-RADS values level.

**App cuts (≤ 12 s utterances, what the app decodes):**

| gipformer1.5-68m | WER | NumER | TermER | TR-Acc | NegER | Noise | p50 utt | No critical error | TR (dictated) | TR (computed) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| no hotwords | 13.4% | 2.8% | 24.4% | 95.8% | 38.2% | 2/17 | 0.29 s | 5/44 | 12% | 66% |
| hotwords 0.5 | 12.8% | 2.8% | 22.8% | 95.8% | 36.8% | 2/17 | 0.31 s | 5/44 | 14% | 67% |
| hotwords 1 | 12.4% | 2.8% | 22.1% | 95.8% | 36.8% | 2/17 | 0.34 s | 4/44 | 12% | 68% |
| hotwords 1.5 (before) | 11.9% | 2.8% | 20.6% | 95.8% | 36.8% | 2/17 | 0.36 s | 3/44 | 15% | 68% |
| **hotwords 2 (now)** | **11.2%** | **2.8%** | 19.1% | **96.5%** | 34.2% | 2/17 | 0.33 s | 4/44 | 18% | **71%** |
| hotwords 2.5 | 11.0% | 2.8% | 18.4% | 95.8% | 34.2% | 2/17 | 0.41 s | 6/44 | 23% | 71% |
| hotwords 3 | 10.9% | 3.1% | 17.9% | 93.7% | 35.5% | 2/17 | 0.36 s | 6/44 | 22% | 71% |
| hotwords 4 | 11.6% | 4.0% | 18.5% | 85.9% | 38.2% | 2/17 | 0.28 s | 5/44 | 21% | 68% |

**20 s cuts (round-1 protocol):**

| gipformer1.5-68m | WER | NumER | TermER | TR-Acc |
| --- | --- | --- | --- | --- |
| no hotwords | 11.6% | 1.5% | 22.4% | 98.6% |
| hotwords 0.5 | 10.9% | 1.5% | 20.7% | 98.6% |
| hotwords 1 | 10.5% | 1.5% | 19.7% | 98.6% |
| **hotwords 2** | **9.6%** | 1.5% | 17.3% | **98.6%** |
| hotwords 2.5 | 9.6% | 1.6% | 17.0% | 97.2% |
| hotwords 3 | 9.5% | 1.7% | 16.7% | 96.5% |
| hotwords 4 | 9.8% | 2.4% | 16.5% | 89.4% |

- **Score 2 over 1.5 (app cuts, paired bootstrap):** WER −0.66 points [−0.89, −0.42] and
  TermER −1.4 points [−2.1, −0.9], both outside the noise. NumER, TR-Acc, term insertions
  (TermFP 0.7%) and no-speech clips (2/17) stay the same. On 20 s cuts, score 2 over no
  hotwords gives WER −2.0 points and TermER −5.1 points, with numbers and TI-RADS level.
- **Above 2, the cost appears.** From 2.5 up, TR-Acc drops on the 20 s cuts (98.6% → 97.2%),
  and at 3 it drops on both cuts, along with NumER. At 4, one TI-RADS value in seven is lost.
  The WER gain from 2 to 2.5 is 0.24 points: real, but small next to the risk to numbers.
- Downstream fields at score 2 are at least as good as at 1.5 on every field but nodule size
  (60% → 59%, one nodule). Computed TI-RADS rises from 68% to 71%; these are small samples
  (73 nodules).
- Latency does not change: the p50 differences between scores (0.28-0.41 s) do not follow
  the score and are within the CPU timing noise noted under Limitations.
- One thing to watch: on 20 s cuts, score 2 flips one more negation than no hotwords (3 vs 2
  out of 76), and the lymph-node impression is wrong in one of the 4 lymph cases. App cuts show
  neither.

**Decision:** `HOTWORDS_SCORE = 2.0` in `backend/app/adapters/asr/biasing.py`. The app and
the benchmark both read this value.

## Limitations

- Same 44 synthetic recordings as round 1 (~34 min, scripts as references, readers' slips
  count as errors). Rankings with non-overlapping paired CIs are solid. Smaller gaps, the
  downstream field differences (73 nodules, 4 lymph cases) and anything about real clinical
  dictation are not.
- gipformer1.5's training data is not disclosed. Its card reports results on VietMed/MultiMED,
  so medical audio may be in training. Those are not this test set (synthetic, recorded
  in-house), but the licence and data provenance should be confirmed with the authors before
  shipping.
- Parakeet was measured through a community ONNX export that is broken. The original NeMo
  model was not tested (gated access).
- MOSS ran in emulated bf16 on a GPU without bf16 units. On a newer GPU it would be several
  times faster, but its accuracy would be the same.
- CPU timings vary with background load (Zipformer-30M's RTF on 20 s cuts was 0.031 in round 1
  and 0.042 here). Within-round comparisons are fair: all runs were sequential on an otherwise
  idle machine.
- One PhoWhisper-large run stalled once on the GPU, with no output for 2 h. A clean re-run
  matched round 1, and its numbers are the ones reported.

## Reproduce

See `eval/asr/README.md`, "Round 2". In short:

```bash
<bench>/.venv/Scripts/python eval/asr/download.py --models-dir <bench>/models
<bench>/.venv/Scripts/python eval/asr/convert.py --models-dir <bench>/models --only phoasr-whisper-small
# per cut (work-r2, work-app-r2): run.py with the venv each model needs, then the variants
python eval/asr/score.py --work-dir <bench>/work-app-r2 --out eval/results/asr-round2-app
uv run --all-extras python eval/asr/downstream.py --work-dir <bench>/work-app-r2 --out eval/results/asr-round2-app
# hotword score sweep (follow-up), per cut
for s in 0.5 1 1.5 2 2.5 3 4; do <bench>/.venv/Scripts/python eval/asr/run.py --work-dir <bench>/work-app-r2 \
    --models-dir <bench>/models --only gipformer1.5-68m --variant hotwords --hotwords-score $s; done
```
