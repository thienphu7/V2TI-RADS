# 10. The fast ASR engine uses gipformer1.5-68M

Date: 2026-11-16

## Status

Accepted. Replaces the fast engine's model (hynt/Zipformer-30M-RNNT-6000h); the accurate engine
(PhoWhisper-large) is unchanged.

## Context

The fast mode (Nhanh) decodes each utterance on the CPU with a Zipformer RNN-T transducer
through sherpa-onnx, with the TI-RADS hotwords of `backend/app/adapters/asr/biasing.py`. Its
model was hynt/Zipformer-30M-RNNT-6000h, which is licensed CC BY-NC-ND 4.0: it cannot be used
in a commercial product without a separate licence from its authors.

The round-2 ASR benchmark (`eval/results/2026-11-15-asr-benchmark-round2.md`) compared new
local Vietnamese models with both engines on the same 44 synthetic recordings, cut the way the
app cuts. g-group-ai-lab/gipformer1.5-68M-rnnt (MIT) was the best model overall:

| App cuts, with biasing | WER | NumER | TermER | TR-Acc | p50 / utterance | Computed TR downstream |
| --- | --- | --- | --- | --- | --- | --- |
| gipformer1.5-68M, hotwords 1.5 | **11.9%** | **2.8%** | 20.6% | **96%** | 0.36 s (CPU) | **68%** |
| Zipformer-30M, hotwords 1.5 (before) | 14.2% | 5.6% | 21.7% | 89% | 0.28 s (CPU) | 55% |
| PhoWhisper-large, glossary_prev | 13.7% | 7.4% | **15.3%** | — | ~3.4 s (GPU) | 52% |

It also leads on most report fields after extraction (composition, echogenicity, shape, nodule
and lobe size) and hallucinates on 2 of 17 no-speech clips instead of 17. Paired-bootstrap
intervals of the WER and NumER gains exclude 0; the downstream field gaps (73 nodules) are
suggestive, not proven.

## Decision

1. The fast engine runs gipformer1.5-68M in fp32 with the same hotword list, at score 2
   (re-tuned for this model; see below).
   `V2T_ASR_ZIPFORMER_DIR` (and `ZIPFORMER_HOST_DIR` in Docker) points at the folder written by
   `eval/asr/download.py --only gipformer1.5-68m`, which pins the revision.
2. The adapter is unchanged apart from its name: `ZipformerAsrEngine` loads any sherpa-onnx
   transducer folder, and was checked to reproduce the benchmark transcripts token for token,
   hotwords included. Status, audit and stored transcripts report the engine as
   `gipformer1.5-68m`. The setting names and the "Nhanh (Zipformer)" label stay: gipformer is a
   Zipformer.
3. The int8 export is not used: it saves ~10% latency but costs 1.4-1.7 WER points.
4. The accurate engine stays PhoWhisper-large with glossary_prev; it still has the lowest
   medical-term error.

## Consequences

- The fast engine's licence allows commercial use (MIT); its training data is not disclosed.
- About 80 ms more per utterance and 0.6-1.8 GB RAM for the fast engine.
- Transcripts stored before this change keep the engine name `zipformer-30m-rnnt`.
- The hotword score was re-tuned for gipformer1.5 (sweep 0.5-4, report section "Hotword
  score for gipformer1.5"): score 2 lowers WER to 11.2% and TermER to 19.1% on app cuts, with
  numbers and TI-RADS values level. From 2.5 up, TI-RADS values start to slip.
- The evidence is synthetic dictation by non-clinical readers; it should be confirmed on real
  dictation in the department.
