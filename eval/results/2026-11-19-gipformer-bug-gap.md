# gipformer1.5-68M: bug or gap, hotwords and TI-RADS spellings (2026-11-19)

Question: are the fast engine's remaining errors on domain terms a search or biasing problem
the model could already solve ("bug"), or words it does not hear ("gap", needs data)? And do
the two changes chosen from that check (hotwords "nang" and "sát eo"; TI-RADS spellings "tia",
"tidat", "tiros") help without side effects?

## Short answer

1. **A wider search does not help**: beam 4 → 16 changes WER 11.0% → 10.9% and term errors
   19.1% → 18.5%, within noise. Only 1% of term errors are search errors.
2. **About one term error in five is a near miss; half are not heard.** Scored by the model
   itself, 22% of term errors lose by at most 5 nats (biasing can still win them), 51% by more
   than 10 nats, close to what the model gives a wrong finding it is sure about.
3. **Hotwords "nang" and "sát eo"** (in-sample): term errors 19.1% → 18.5%, "nang" heard right
   12 → 18 of 22, "sát eo" 4 → 7 of 13; numbers, TI-RADS values, extra terms and noise level.
   Not confirmed on new audio: the 7 new scripts contain neither phrase.
4. **TI-RADS spellings "tia", "tidat", "tiros"**: in-sample, dictated TI-RADS 34 → 40 of 68
   nodules. On the 7 new recordings the result is even: computed TR +1 of 6 nodules, but one
   case (SYN-129) exposes a nodule split the rules already make (see Known issue).

## Setup

| Item | Value |
| --- | --- |
| Model | gipformer1.5-68M fp32 ONNX (revision dd9227d), sherpa-onnx 2.0.1, CPU |
| Decoding | app settings: `modified_beam_search`, 4 active paths, hotword score 2 |
| Held-out set | 38 synthetic recordings, 3 non-clinical readers, cut with the app's Silero VAD (end silence 1000 ms): 237 utterances, 24 noise clips. The hotwords and spellings were chosen from errors on this set (**in-sample**) |
| New set | the 7 recordings never used to choose a change (SYN-003, 005, 015, 071, 129, 132, 133; all 3 readers): 36 utterances, ~4.7 min, same cutting |
| References | the reading scripts, not verbatim transcripts (reader slips count as errors) |
| Metrics | `eval/asr/score.py` (`score_one`); report fields: `eval/slm/score.py` (`score_case`) after the app's rule extraction |

## Step 1: wider beam (held-out, app cuts)

| Run | WER | NumER | TermER | TR-Acc | Ins | TermFP | Noise clips with text |
|---|---|---|---|---|---|---|---|
| no hotwords, beam 4 | 13.2% | 2.5% | 24.4% | 97.0% | 0.8% | 0.6% | 6/24 |
| hotwords 2, beam 4 (app) | 11.0% | 2.4% | 19.1% | 97.0% | 0.7% | 0.6% | 6/24 |
| hotwords 2, beam 8 | 11.0% | 2.5% | 18.9% | 97.0% | 0.8% | 0.6% | 7/24 |
| hotwords 2, beam 16 | 10.9% | 2.7% | 18.5% | 97.0% | 0.8% | 0.6% | 7/24 |

## Step 2: the model scores the right words against its own output

For each error, the utterance with only that error repaired (the reference words put back) is
scored by the transducer: Δ = log P(repaired | audio) − log P(output | audio), in nats, summed
over alignments with at most one token per frame (the topology the decoder searches), from the
encoder, decoder and joiner ONNX files. The feature pipeline reproduces sherpa-onnx greedy
decoding on 19 of 20 utterances (the 20th differs by one near-tied first word).

Calibration: correctly recognised terms swapped for a wrong term of the same kind ("giảm âm"
→ "tăng âm", "thùy phải" → "thùy trái"): median Δ −21.1, 97% below −10.

| Errors (app run) | n | median Δ | ≥ 0 (search) | −2…0 | −5…−2 | −10…−5 | < −10 |
|---|---|---|---|---|---|---|---|
| domain terms | 272 | −10.3 | 1% | 6% | 15% | 27% | 51% |
| numbers | 35 | −4.0 | 3% | 23% | 29% | 17% | 29% |
| calibration | 344 | −21.1 | 0% | 0% | 0% | 2% | 97% |

Largest term-error classes:

| Reference → output | n | median Δ | Reading today |
|---|---|---|---|
| thùy → thì / tùy | 72 | −6 … −10 | read as the lobe (ontology `asr` patterns) |
| thùy → từ | 10 | −9.7 | per-physician voice profile only (by design) |
| tirads → t | 26 | −18.9 | read (lexicon, `_TR_HEARD`) |
| tirads → tidat / tia / tiros | 18 | −11 … −16 | **added in this change** |
| nang → nam | 6 | −1.9 | near miss: **hotword added** |
| sát → xác | 6 | −5.0 | near miss: **hotword "sát eo" added** |

Zipformer-30M writes "thì phải/trái" for "thùy phải/trái" on the same audio too (66 times),
so these confusions follow the audio (fast speech), not one model. Hotwords at score 2 add
about 2 nats per token, far below the 6–10 nats of the "thì phải" class, and scores of 2.5 and
up already cost numbers and TI-RADS values (`2026-11-15-asr-benchmark-round2.md`).

## Hotwords "nang" and "sát eo" (held-out, in-sample)

| Run (beam 4) | WER | NumER | TermER | TR-Acc | Ins | TermFP | Noise | "nang" right / 22 | "sát eo" right / 13 |
|---|---|---|---|---|---|---|---|---|---|
| app list before | 11.0% | 2.4% | 19.1% | 97.0% | 0.7% | 0.6% | 6/24 | 12 | 4 |
| + "nang" | 10.9% | 2.5% | 18.7% | 97.0% | 0.7% | 0.6% | 6/24 | 18 | 4 |
| + "sát eo" | 10.9% | 2.4% | 18.9% | 97.0% | 0.8% | 0.6% | 6/24 | 12 | 7 |
| **+ both (this change)** | **10.8%** | 2.5% | **18.5%** | 97.0% | 0.8% | 0.6% | 6/24 | **18** | **7** |

New set: the transcripts with the old and the new list are identical word for word (WER 8.4%,
NumER 0.8%, TermER 13.3%, TR-Acc 100%, 1 of 16 noise clips with text): no side effect, and
no evidence of the gain either.

## TI-RADS spellings: report fields after the rule extraction

| Set | Rules | Cases without a critical error | Dictated TR | Computed TR | Nodule count | Nodule size | Composition |
|---|---|---|---|---|---|---|---|
| held-out 38 (in-sample) | develop | 9/38 | 34/68 | 48/68 | 56/76 | 53/68 | 58/68 |
| held-out 38 (in-sample) | this change | 9/38 | 40/68 | 50/68 | 58/76 | 54/68 | 60/68 |
| new 7 | develop | 2/7 | 5/6 | 4/6 | 13/14 | 3/6 | 6/6 |
| new 7 | this change | 2/7 | 5/6 | 5/6 | 12/14 | 3/6 | 5/6 |

Held-out rows use each branch's own transcripts (hotword list of develop vs of this change).
On the new set, the count and composition losses are one case, SYN-129 (below).

"tia" next to a number: "tia" occurs in none of the 180 reading scripts (`eval/slm/data`),
and every "tia" in the gipformer and Zipformer outputs (held-out and new) stands where
TI-RADS was dictated. Only a whole level 1–5 after it counts: "tia 4.2 nhân 3" and "tia bốn
chấm hai nhân ba" stay sizes, "tia sáng" sets nothing (control tests). "tia 3 lần" would read
as TR3; it is not a dictated phrase.

## Known issue (not changed)

SYN-129: once the level after "kết luận" is read, the rules split one nodule in two. develop
does the same with the plain spelling ("tirads bốn" in place of "tia bốn"): the first
utterance (lobe sizes followed by "nhu mô hai thùy giảm âm") opens a nodule. To be fixed in
the rules separately.

## Limitations

- Synthetic dictation by 3 non-clinical readers; 38 + 7 recordings. Differences of one or two
  cases are within noise.
- The hotwords and spellings were chosen on the held-out set. On the new set the hotword
  phrases never occur and the new spellings occur once ("tia bốn", SYN-129); the other
  TI-RADS words there ("tirad", "ti", "t") were already read before this change.
- References are scripts: reader slips and VAD clipping count as errors, so the "not heard"
  share in step 2 is an upper bound.

## Reproduce

Recordings, cut audio and transcripts stay off the repo (local only). The transducer scoring
of step 2 was done with an offline script outside this change; steps 1 and the hotword rows
use `sherpa_onnx.OfflineRecognizer.from_transducer` with the settings above and
`eval/asr/score.py`; the report-field rows use the app's `extract → merge → to_contract` and
`eval/slm/score.py`, as `eval/asr/downstream.py` does.
