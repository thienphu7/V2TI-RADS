# ASR: VietNote-Zipformer-78M against the current engines (2026-12-02)

Question: does `Kaisye/VietNote-Zipformer-78M-Streaming` beat either engine the app uses today
on the TI-RADS dictations?

- **Fast engine (CPU):** gipformer1.5-68M with hotwords at score 2 (ADR 0010).
- **Accurate engine (GPU):** PhoWhisper-large with the glossary and previous-line prompt.

## Short answer

1. **No. VietNote is clearly worse than both engines on every ASR metric that matters here.**
   On the app's cuts with hotwords it has WER 21.0%, against 11.2% for gipformer1.5 and 13.7%
   for prompted PhoWhisper-large. Its NumER is 11.2%, against 2.8% and 7.4%. Its TermER is
   31.9%, against 19.1% and 15.3%. Every one of these gaps has a paired-bootstrap CI that
   excludes 0.
2. **The report suffers too.** After the app's extraction, 6/38 test dictations come out
   without a critical error, against 11/38 for gipformer1.5 and 13/38 for prompted PhoWhisper.
   Only 40% of nodule sizes are right, against 78% and 53%.
3. **It is slower than gipformer1.5 on the CPU.** It takes 0.42-0.50 s per utterance (p50),
   against 0.33 s.
4. **Licence: CC BY-NC-SA 4.0 (non-commercial) at the current revision.** The card says
   weights downloaded before 2026-11-25 were Apache-2.0; this benchmark uses the current
   weights. Like Zipformer-30M before it, it could not ship in a hospital product without a
   separate licence.
5. **Do not adopt.** The model's strength is Vietnamese–English code-switching and general
   speech (FLEURS, GigaSpeech2), which this dictation task barely needs. On thyroid
   dictation it mishears the anatomy words ("thùy" → "thì"/"thủy") and drops number words.

## Setup

| Item | Value |
| --- | --- |
| Model | `Kaisye/VietNote-Zipformer-78M-Streaming` @ `8227a1c`: the **offline** exports (`offline/fp32`, `offline/int8`), 78M parameters, BPE 6,144 lower-case tokens. The app decodes whole utterances, and the card says offline is ~1 point better than streaming; the streaming exports were not run |
| Runtime | sherpa-onnx `OfflineRecognizer`, the same as gipformer1.5: CPU, 4 threads, `modified_beam_search`, 4 active paths |
| Hotwords | the app's list from `backend/app/adapters/asr/biasing.py` (current develop), **written in lower case** to match this model's tokens. The app writes it in upper case for gipformer; `run.py` now picks the case from `tokens.txt`. Scores 1, 1.5, 2 and 3 were run on the app cuts |
| Audio | the 44 synthetic recordings of round 2. **App cuts** = `work-app-r2` (≤ 12 s utterances, energy VAD, 0.8 s end silence); **20 s cuts** = `work-r2` (the round-1 protocol). These are the same cuts the gipformer1.5 and PhoWhisper rows were decoded on |
| ASR metrics | `eval/asr/score.py` (WER, NumER, TermER, TR-Acc, …), all 44 recordings |
| Downstream | `eval/asr/downstream.py` on current develop: the app's rule-based extraction, scored on the **38 test-split cases** (few-shot cases excluded since 2026-11-24). All rows below were re-scored with the same code |
| Comparison rows | existing transcripts of round 2 and of the hotword sweep (2026-11-16) |

## Results: app cuts (what the app decodes)

| Configuration | WER (95% CI) | NumER | TermER | TR-Acc | Noise clips with text | p50 / p95 utt | RAM |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **gipformer1.5-68m + hotwords 2** *(fast engine today)* | **11.2%** (9.6–13.0) | **2.8%** | 19.1% | **96.5%** | **2/17** | 0.33 / 0.57 s | 0.6 GB |
| phowhisper-large + glossary_prev *(accurate engine today)* | 13.7% (11.5–16.0) | 7.4% | **15.3%** | 93.0% | 17/17 | 3.38 / 4.80 s (GPU) | 3.2 GB + 2.3 GB VRAM |
| gipformer1.5-68m, no hotwords | 13.4% (11.9–15.1) | 2.8% | 24.4% | 95.8% | 2/17 | 0.29 / 0.46 s | 1.0 GB |
| vietnote-zipformer-78m + hotwords 1 | 21.0% (18.8–23.1) | 11.1% | 32.0% | 92.3% | 17/17 | 0.39 / 0.65 s | 0.6 GB |
| vietnote-zipformer-78m + hotwords 2 | 21.0% (18.8–23.2) | 11.2% | 31.9% | 90.8% | 17/17 | 0.42 / 0.62 s | 0.6 GB |
| vietnote-zipformer-78m + hotwords 3 | 20.7% (18.4–22.8) | 11.3% | 30.9% | 90.8% | 17/17 | 0.39 / 0.60 s | 0.6 GB |
| vietnote-zipformer-78m, no hotwords | 21.4% (19.1–23.6) | 11.2% | 33.0% | 90.8% | 17/17 | 0.50 / 0.93 s | 0.6 GB |
| vietnote-zipformer-78m int8 | 25.6% (23.3–27.9) | 19.0% | 35.5% | 84.5% | 2/17 | 0.33 / 0.63 s | 0.4 GB |

Paired bootstrap over recordings, VietNote + hotwords 2 minus the engine (points, 95% CI):

| Against | WER | NumER | TermER | TR errors |
| --- | --- | --- | --- | --- |
| gipformer1.5 + hotwords 2 | +9.8 [+8.5, +11.1] | +8.4 [+6.1, +10.8] | +12.8 [+11.2, +14.4] | +5.6 [−0.6, +12.3] |
| PhoWhisper-large + glossary_prev | +7.3 [+5.9, +8.7] | +3.7 [+1.2, +6.5] | +16.7 [+14.6, +18.9] | +2.1 [−3.3, +7.6] |

- Hotwords help VietNote only a little. At score 2, WER falls 0.34 points [−0.66, −0.04] and
  TermER 1.0 point; numbers do not change. For gipformer1.5 the same list gives 2.2 WER
  points. Score 3 is slightly better than 2 on words but no better on TI-RADS.
- The int8 export loses another 4 WER points and doubles the number errors. Do not use it.
- VietNote writes text on all 17 no-speech clips, as Zipformer-30M and PhoWhisper do;
  gipformer1.5 writes text on 2.

## Results: 20 s cuts (round-1 protocol)

| Model (no biasing) | WER | NumER | TermER | TR-Acc |
| --- | --- | --- | --- | --- |
| gipformer1.5-68m | **11.6%** | **1.5%** | **22.4%** | **98.6%** |
| phowhisper-large | 15.2% | 2.8% | 23.5% | 97.2% |
| zipformer-30m-rnnt | 14.8% | 4.0% | 24.8% | 94.4% |
| vietnote-zipformer-78m | 19.7% | 8.9% | 32.8% | 90.8% |
| vietnote-zipformer-78m int8 | 25.6% | 20.4% | 35.0% | 87.3% |

The ranking is the same as on the app cuts. VietNote is behind gipformer1.5 by +8.1 WER points
[+6.7, +9.5] and +7.3 NumER points [+5.3, +9.6], and behind PhoWhisper-large by +4.5 WER
points [+3.0, +6.0]. It is also behind the earlier fast engine, Zipformer-30M.

## Downstream: report fields after the app's extraction (app cuts, 38 test cases)

| Transcript | No critical error | Comp. | Echo. | Shape | Margin | Foci | Nodule size | Lobe size | Nodule count | TR (dictated) | TR (computed) | Omitted | Wrong | Phantom nodules |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| script (ceiling) | 34/38 | 96% | 100% | 100% | 100% | 100% | 96% | 100% | 95% | 93% | 96% | 2% | 0% | 4% |
| **gipformer1.5 + hotwords 2** | 11/38 | **87%** | **89%** | **84%** | **73%** | 62% | **78%** | **72%** | 82% | **59%** | **71%** | **20%** | **5%** | **12%** |
| phowhisper-large + glossary_prev | **13/38** | 76% | 69% | 65% | **73%** | 49% | 53% | 71% | **83%** | 50% | 53% | 26% | 11% | 16% |
| zipformer-30m-rnnt + hotwords 1.5 | 9/38 | 75% | 73% | 71% | 64% | **64%** | 57% | 67% | 75% | 22% | 54% | 29% | 11% | 14% |
| vietnote-zipformer-78m + hotwords 2 | 6/38 | 78% | 58% | 51% | 55% | 36% | 40% | 64% | 76% | 29% | 53% | 37% | 17% | 20% |
| vietnote-zipformer-78m | 6/38 | 78% | 58% | 49% | 44% | 38% | 40% | 64% | 76% | 26% | 54% | 38% | 17% | 18% |
| vietnote-zipformer-78m int8 | 1/38 | 75% | 55% | 45% | 47% | 36% | 28% | 36% | 74% | 21% | 46% | 43% | 21% | 24% |

On the 20 s cuts, 8/38 VietNote dictations are free of critical errors, against 14/38 for
gipformer1.5 + hotwords 2 and 12/38 for PhoWhisper-large. Raw tables:
`eval/results/asr-vietnote*/downstream_summary.csv` (git-ignored).

Apart from its own int8 export, VietNote has the most omitted values (37%) and the most
wrong values (17%) of these rows. The physician would have to correct about twice as many fields as with gipformer1.5.

## Where it fails

On the app cuts with hotwords 2, VietNote makes 724 substitutions, 270 deletions and 63
insertions. gipformer1.5 + hotwords 2 makes 414, 107 and 42.

| Error | VietNote | gipformer1.5 | Effect |
| --- | --- | --- | --- |
| "thùy" → "thì" / "thủy" / "từ" / "tùy" | 97 + 56 + 14 + 10 | 57 + 1 + 9 + 30 | lobe not named, so findings attach to the wrong lobe or none |
| "nhân" deleted / → "nhưng" | 40 / 25 | 23 / 13 | sizes "a nhân b nhân c" break apart |
| number words deleted ("chấm", "mười", "bốn", "năm", "một", "ba", "bảy" …) | 136 | 23 | wrong or missing sizes (NumER 11% vs 3%) |
| "giới hạn" → "giới hàng", "trục" → "chục" / "chụp" | 13, 17 | 2, 8 | margin and orientation phrases missed |
| "vi vôi hóa" → "vivo …" | 7 | 0 | microcalcification missed |

Two error types are new compared with the round-2 models: whole number words dropped, and
English-looking pieces ("vivo", "x") in place of Vietnamese syllables. Both fit a model
trained partly on code-switched speech, on ~1,500 h of audio, with no medical dictation.

## Decision

- **Keep gipformer1.5-68M + hotwords 2 as the fast engine and PhoWhisper-large +
  glossary_prev as the accurate engine.** VietNote is behind both on words, numbers and
  terms, and behind gipformer1.5 on speed.
- `models.py` and `download.py` keep the entries so the result can be reproduced; the app is
  not changed.

## Limitations

- Same 44 synthetic recordings and cuts as round 2 (scripts as references, reader slips count
  as errors). The app now cuts with Silero VAD and 1.0 s end silence; the energy-VAD app cuts
  used here are the ones all the other rows were decoded on.
- The gipformer1.5 + hotwords 2 transcripts come from the 2026-11-16 sweep, which used the
  hotword list of that day. The VietNote hotword runs use today's list, which also has "nang"
  and "sát eo" (2026-11-19). This favours VietNote slightly, and it is still far behind. The
  rows without biasing are unaffected.
- The streaming exports and the companion ITN and punctuation models were not run. The app
  does its own number reading and decodes offline, so they would not change this comparison.
- CPU timings vary with background load, so compare them within this report only.

## Reproduce

```bash
<bench>/.venv/Scripts/python eval/asr/download.py --models-dir <bench>/models --only vietnote-zipformer-78m
for wd in work-app-r2 work-r2; do <bench>/.venv/Scripts/python eval/asr/run.py --work-dir <bench>/$wd \
    --models-dir <bench>/models --only vietnote-zipformer-78m vietnote-zipformer-78m-int8; done
for s in 1 1.5 2 3; do <bench>/.venv/Scripts/python eval/asr/run.py --work-dir <bench>/work-app-r2 \
    --models-dir <bench>/models --only vietnote-zipformer-78m --variant hotwords --hotwords-score $s; done
<bench>/.venv/Scripts/python eval/asr/run.py --work-dir <bench>/work-r2 --models-dir <bench>/models \
    --only vietnote-zipformer-78m --variant hotwords --hotwords-score 2
<bench>/.venv/Scripts/python eval/asr/score.py --work-dir <bench>/work-app-r2 --out eval/results/asr-vietnote-app
uv run --all-extras python eval/asr/downstream.py --work-dir <bench>/work-app-r2 --out eval/results/asr-vietnote-app
# and the same two scoring commands for work-r2 -> eval/results/asr-vietnote
```
