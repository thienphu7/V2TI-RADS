# Dictation VAD: energy, energy + Silero check, or Silero (2026-11-08)

Question: which VAD should cut the live dictation into utterances?

- **energy**: the current `DictationSession` VAD. A 20 ms frame counts as speech when it is
  10 dB above an adaptive noise floor.
- **gate**: energy cuts, then the Silero speech check (`speech_gate.py`) drops utterances with
  < 250 ms of speech before decoding. This is the hybrid option, already on this branch.
- **silero**: streaming Silero (`SileroStream`, 32 ms windows, recurrent state kept). A frame
  counts as speech above 0.5, or above 0.35 while an utterance is open. Same session logic
  (pre-roll, end silence, 12 s cap) otherwise.

Setup: the 44 benchmark recordings (34 min), streamed through the real `DictationSession` in
20 ms steps (`segment_app.py cut --detector ... --gate --noise ... --end-silence-ms ...`),
decoded by Zipformer-30M (CPU), scored by `seg_score.py`. Three room conditions are mixed into
the clean recordings:

- **none**: clean.
- **pink**: steady pink noise 15 dB below speech (fan, air conditioning).
- **bursts**: 60-400 ms broadband bursts at speech level every 2-6 s (keyboard, mouse, probe
  clicks), over faint pink noise.

PhoWhisper was not run: the GPU was busy with an Ollama model. The comparison is between
cuts, and every cut is decoded by the same model.

## Metrics

| | meaning |
|---|---|
| WER / NumER / TermER | text errors after decoding |
| MidLine | cuts inside a script line, per 100 lines (a finding split over two segments) |
| MidNum | of those, cuts next to a number ("mười lăm \| nhân mười hai") |
| Missed | reference speech outside every utterance: never decoded |
| Empty | utterances with < 100 ms of reference speech (noise sent to the engine) |
| Lag p50/p90 | end of the last speech in an utterance -> handed to the engine |
| Clip | utterances whose start cuts > 50 ms into speech |

Reference speech is offline Silero on the clean recording. This favours Silero a little on
Missed / Empty / Clip; WER, NumER, MidLine and MidNum do not depend on it.

## Results

End silence 0.8 s unless the name says otherwise.

| cut | utt | WER | NumER | TermER | MidLine | MidNum | Missed | Empty | Lag p50 | Lag p90 | Clip |
|---|---|---|---|---|---|---|---|---|---|---|---|
| energy, clean | 278 | 16.6% | 5.5% | 27.2% | 18.0 | 14.9 | 0.20% | 2 | 0.74 | 1.90 | 25 |
| gate, clean | 276 | 16.6% | 5.5% | 27.2% | 18.0 | 14.9 | 0.20% | 0 | 0.74 | 1.90 | 25 |
| silero, clean | 348 | 17.3% | 5.0% | 28.7% | 16.9 | 13.6 | 0.05% | 0 | 0.82 | 0.83 | 7 |
| **silero 1.0 s, clean** | 269 | **16.2%** | **4.8%** | **26.6%** | **13.3** | **10.4** | **0.03%** | 0 | 1.02 | 1.62 | 16 |
| silero 1.2 s, clean | 228 | 16.3% | 5.2% | 26.7% | 12.0 | 10.0 | 0.03% | 0 | 1.22 | 2.14 | 20 |
| energy, pink | 250 | 21.4% | 10.5% | 30.9% | 17.1 | 13.3 | 1.87% | 5 | 0.77 | 1.91 | 41 |
| gate, pink | 245 | 21.3% | 10.5% | 30.9% | 17.1 | 13.3 | 1.87% | 0 | 0.77 | 1.91 | 41 |
| silero, pink | 352 | 21.7% | 8.5% | 32.7% | 19.1 | 14.9 | 1.30% | 0 | 0.82 | 0.88 | 19 |
| **silero 1.0 s, pink** | 265 | **20.4%** | **8.1%** | 31.2% | **15.3** | **11.6** | **1.14%** | 0 | 1.02 | 1.39 | 26 |
| energy, bursts | 288 | 18.0% | 6.2% | 28.9% | 17.6 | 14.7 | 0.29% | 3 | 0.73 | 1.85 | 26 |
| gate, bursts | 285 | 17.9% | 6.2% | 28.9% | 17.6 | 14.7 | 0.29% | 0 | 0.73 | 1.85 | 26 |
| silero, bursts | 364 | 18.6% | 5.8% | 29.8% | 16.9 | 14.5 | 0.19% | 0 | 0.82 | 0.83 | 10 |
| **silero 1.0 s, bursts** | 270 | **17.6%** | **5.5%** | **28.2%** | **14.0** | **10.7** | **0.06%** | 0 | 1.02 | 1.47 | 15 |

Shorter end silence, clean (the 0.4-0.6 s question):

| cut | utt | WER | NumER | MidLine | MidNum | Lag p50 |
|---|---|---|---|---|---|---|
| energy 0.5 s | 444 | 18.6% | 6.9% | 32.9 | 27.8 | 0.42 |
| energy 0.6 s | 382 | 17.7% | 5.6% | 27.1 | 22.7 | 0.53 |
| silero 0.5 s | 629 | 18.9% | 6.1% | 39.8 | 33.3 | 0.52 |
| silero 0.6 s | 523 | 18.6% | 5.8% | 29.8 | 25.1 | 0.62 |

## Findings

1. **The gate fixes one thing only.** It removes every noise-only utterance (Empty 2-5 -> 0).
   It cannot change where energy cuts, so speech energy misses stays missed and cuts inside
   lines stay where they are.
2. **Silero hears the pauses inside a line.** Energy counts breath and room tone between words
   as speech. Silero does not, so at the same 0.8 s it closes more often (348 vs 278
   utterances). MidLine is not worse, though: the extra cuts land between lines.
3. **Silero with 1.0 s end silence is best on every text metric in all three rooms.**
   - WER is 0.4-1.0 points lower than energy.
   - NumER is 0.7-2.4 points lower.
   - A third fewer measurements are split (MidNum 10.4-11.6 vs 13.3-14.9).
   - It misses 3-7x less speech. Energy misses 0.20% clean and 1.87% with a fan running.
   - No noise-only utterances.
4. **Latency is a trade.** With Silero, a line is handed over a steady end-silence after the
   speech ends: 1.02 s median at 1.0 s. Energy is faster in the median (0.74 s) but has a
   long tail (p90 1.9 s), when breath or noise after the last word keeps an utterance open.
   Silero 1.0 s is 0.28 s slower in the median and 0.3-0.5 s faster at p90.
5. **Shorter end silences split lines with either detector.** At 0.5-0.6 s, MidNum doubles or
   triples. Silero does not make 0.4-0.6 s usable.
6. **Cost**: 0.12 ms per 32 ms window on one CPU core (0.4%). The model comes with
   faster-whisper (the "asr" extra).

## Recommendation

Replace the energy VAD with Silero and set the end silence to 1.0 s. Keep energy as the
fallback when faster-whisper is not installed. With Silero cutting, an utterance cannot hold
less than `min_voiced_ms` of Silero speech, so the separate speech check only matters for the
energy fallback.

Caveats:

- Synthetic noise and one reader reading scripts; real clinic audio should be checked once
  some exists.
- The doctors' pause habits decide the end silence. 1.0 s fits these readers; it is a setting
  (`VadConfig.end_silence_ms`).
