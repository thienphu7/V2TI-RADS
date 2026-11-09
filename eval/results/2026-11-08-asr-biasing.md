# ASR domain biasing: Whisper prompt and Zipformer hotwords (2026-11-08)

Question: is it worth turning on (a) an `initial_prompt` for PhoWhisper and (b) contextual
hotwords for Zipformer in the app?

Setup: the 44 synthetic recordings of the main benchmark (34 min, `2026-11-03-asr-benchmark.md`),
cut two ways:

- **app cuts**: the app's own energy VAD (`DictationSession`, end silence 0.8 s), 278 utterances,
  median 5-10 s (`segment_app.py`). This is what the app decodes.
- **20 s cuts**: Silero VAD, up to 20 s (the main benchmark's cuts).

Plus 17 clips with no speech (2 real pauses between utterances, 5 digital silence, 5 white noise
at -50 dB, 5 at -40 dB). Prompt and hotword lists: `eval/asr/biasing.py`. Metrics: `score.py`.

Variants:

- `glossary`: `initial_prompt` = vocabulary-only sentence list (no numbers, no negations).
- `prev`: `initial_prompt` = last 25 words of the previous final segment (the model's own output).
- `glossary_prev`: both, glossary first.
- `hotwordsN`: sherpa-onnx contextual biasing over BPE tokens, bonus N per matched token,
  `modified_beam_search`, 4 active paths.

## Results: app cuts

| model | WER | NumER | TermER | TI-RADS acc | Ins | TermFP | RTF |
|---|---|---|---|---|---|---|---|
| phowhisper-large | 19.5% | 7.7% | 26.8% | 89% | 3.3% | 0.1% | 0.415 |
| phowhisper-large+prev | 18.4% | 7.3% | 25.1% | 88% | 3.0% | 0.3% | 0.401 |
| phowhisper-large+glossary | 15.1% | 10.1% | 15.6% | 89% | 2.4% | 0.8% | 0.467 |
| **phowhisper-large+glossary_prev** | **13.7%** | 7.4% | **15.3%** | **93%** | 2.6% | 0.7% | 0.472 |
| zipformer-30m-rnnt | 16.6% | 5.5% | 27.2% | 90% | 1.9% | 0.3% | 0.044 |
| **zipformer+hotwords1.5** | 14.2% | 5.6% | 21.7% | 89% | 1.8% | 0.6% | 0.048 |
| zipformer+hotwords3 | 13.9% | 6.0% | 20.7% | 84% | 1.7% | 0.6% | 0.059 |
| zipformer+hotwords5 | 14.9% | 7.8% | 20.9% | 80% | 1.6% | 0.5% | 0.054 |

## Results: 20 s cuts

| model | WER | NumER | TermER | TI-RADS acc | Ins | TermFP | RTF |
|---|---|---|---|---|---|---|---|
| phowhisper-large | 15.2% | 2.8% | 23.5% | 97% | 2.7% | 0.5% | 0.253 |
| **phowhisper-large+glossary** | **8.8%** | 3.3% | **9.8%** | **99%** | 1.8% | 0.8% | 0.317 |
| phowhisper-large+glossary_prev | 9.7% | 3.3% | 11.5% | 98% | 1.9% | 0.8% | 0.317 |
| zipformer-30m-rnnt | 14.8% | 4.0% | 24.8% | 94% | 1.7% | 0.5% | 0.031 |
| zipformer+hotwords1.5 | 12.7% | 4.3% | 19.7% | 94% | 1.7% | 0.7% | 0.051 |
| zipformer+hotwords3 | 12.7% | 5.1% | 19.1% | 85% | 1.5% | 0.7% | 0.052 |

## Hallucination checks

- **Prompt copying**: no segment, in any variant or cut, contains a run of 5+ prompt words that
  the reading lacks (`Copy` = 0).
- **Invented terms** (TermFP): rise from 0.1-0.5% to 0.6-0.8% of reference terms. Small,
  but not zero: the biased models sometimes write a term in the wrong place.
- **Negations**: biasing adds no flip of a negated finding to its positive form. The flips
  counted are (a) a scoring false positive ("không vôi hóa" vs "không có vôi hóa", same meaning)
  and (b) "bờ không đều" in SYN-124/133/135, where unbiased PhoWhisper writes "bờ đèo" and
  unbiased Zipformer writes "bờ đều": both models miss "không" without any bias, so the reader
  most likely skipped it. The glossary only spells the misheard word correctly ("đèo" -> "đều").
  Worth listening to those three clips to confirm.
- **No speech**: both models write text on all 17 clips, with or without biasing.
  PhoWhisper writes whole fake news sentences ("đây là một trong những trường hợp quan trọng
  nhất...", 238-270 words in total); the glossary prompt does not make this worse.
  Zipformer writes one or two words ("VÀ", "ĐÂY", "KHÔNG"; 18-24 words in total). The app's
  VAD keeps most silence away from the model, but a no-speech gate is needed regardless.

## Conclusions

1. **PhoWhisper + glossary prompt: turn on.** On the app's cuts it lowers WER from 19.5% to
  13.7% (with the previous line) and TermER from 26.8% to 15.3%. It is the largest single
  gain measured. NumER rises from 7.7% to 10.1% with the glossary alone on the app's short
  cuts. Adding the previous line keeps it at 7.4%, so the app should use `glossary_prev`.
2. **Zipformer + hotwords, score 1.5: turn on.** WER goes from 16.6% to 14.2% and TermER from
  27.2% to 21.7%, while numbers and TI-RADS stay level. Scores of 3 or more cost numbers and
  TI-RADS accuracy (TI-RADS 90% -> 80-84%).
3. **Previous line alone** gives only a small gain (WER 19.5% -> 18.4%).
4. **Silence gate** is needed for both engines regardless of biasing (separate change).
5. **Speed** (RTF on GTX 1650): prompt +10-15% for PhoWhisper, hotwords +10% for Zipformer.

Caveats: the recordings are synthetic, made by a single reader reading scripts. The terms are
the same ones the glossary lists, so real dictation will gain less.
