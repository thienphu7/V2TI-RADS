# KPI benchmark, round 1: cloud ASR (free tiers) × OpenAI SLM — 2026-12-08

Question: which pipeline meets the board's three targets per case at once?

- Latency: p95 < 25 s.
- Cost: p95 < 500 ₫.
- Physician edit rate per field: upper bound of the 95 % CI < 10 %.

The model choice comes from these measurements (design:
`docs/superpowers/specs/2026-12-08-kpi-benchmark-design.md`).

## Short answer

1. **Several pipelines pass all three targets.** The best is **ElevenLabs `scribe_v2_medical` (with
   keyterms) + `gpt-6-luna`**, on the app's rules + SLM merge:
   - edit rate 2.5 % [1.2–4.2];
   - latency p95 16.1 s;
   - cost p95 250 ₫ (mostly the ASR).

   The local engine of today (gipformer1.5 + rules) is at 14.8 % edits.
2. **ASR quality decides most of the result.**
   - ElevenLabs `scribe_v3` reaches WER 2.4 %, `scribe_v2_medical` 3.1 % and Gemini
     3.1-flash-lite 3.2 %. gipformer1.5 + hotwords is at 11.2 %.
   - With these ASRs, rules alone are already at 4.6–5.6 % edits.
3. **A larger SLM does not buy accuracy here.** `gpt-6.1-terra` and `gpt-6.2-sol` are no better
   than `gpt-6-luna` once the ASR is good. They cost 2–3× more, and `gpt-6.2-sol` misses the
   latency and cost targets.
4. **The rule-based extraction adds no measurable accuracy on top of a strong SLM.**
   - "Rules + SLM" and "SLM alone" differ by 0–0.7 points on every pipeline, inside the CIs
     (n = 38).
   - The rules still matter for what the SLM does not do: live filling while the physician
     dictates, a draft when an API fails, and evidence quotes. That decision is the owner's
     (see Decision).
5. **Round 2 (paid ASR) is not needed to meet the targets.** The open risks are the data, not
   the models: one synthetic reader. Next: confirm on real dictation.
6. **Confirmed through the app** (ADR 0011: cloud mode, SLM as sole source): edit rate 3.7 %
   [1.7–6.3], latency p95 16.1 s, cost p95 about 243 ₫ on the 38 cases. All three targets are
   met (see "Confirmation through the app").

## Setup

| Item | Value |
| --- | --- |
| Audio | 44 synthetic recordings (`asr_bench`, one reader, 34 min). Scored on the **38 test-split cases**; the few-shot cases are excluded |
| ASR, API | Each recording sent **whole, once, after the stop** (`eval/e2e/asr_api.py`); free tiers. Keyterms or glossary come from the app's hotword list |
| ASR, local | gipformer1.5 + hotwords 2 and PhoWhisper-large + glossary_prev: existing transcripts of the app's cuts (2026-11-16 sweep) |
| SLM | OpenAI API, the app's request (`extraction_request`, prompt `onto1.0-30d177a7`), `reasoning_effort=low`. Newer models refuse `temperature=0`, so they run at their default temperature (see Caveats) |
| Pipeline | The app's own code: rules on the transcript lines; SLM on `slm_input(lines)`, one retry if invalid; `merge_slm` → `merge` → `to_contract`. API text is split into sentences to make the lines |
| Scoring | `eval/slm/score.py` against the gold of each script (`eval/e2e/run_e2e.py`) |
| Edit rate | (wrong + invented + omitted slots) / slots in the report. The report's slots are gland + lymph + every slot of each gold or phantom nodule. "Strict" counts only the slots that hold a value in the gold or the draft |
| Latency | API ASR: the whole call. Local ASR: the last utterance only (it decodes during dictation). Plus the SLM call, retries included |
| Cost | List prices in `eval/e2e/prices.json` (sources and date inside) at 26,200 ₫/USD (Vietcombank selling rate, 2026-12-08). Free-tier calls are costed at paid prices |

## ASR (44 recordings, app references)

| ASR | WER (95 % CI) | NumER | TermER | TR-Acc | Call p50 / p95 |
| --- | --- | --- | --- | --- | --- |
| **ElevenLabs `scribe_v3` + keyterms** | **2.4 %** (1.9–3.1) | **0.8 %** | **1.4 %** | 98.6 % | 3.2 / 7.4 s |
| **ElevenLabs `scribe_v2_medical` + keyterms** | 3.1 % (2.3–3.9) | 1.5 % | 1.5 % | 98.6 % | 4.1 / 7.7 s |
| **Gemini `3.1-flash-lite` (audio in)** | 3.2 % (2.5–4.0) | 1.1 % | 3.2 % | 98.6 % | 7.2 / 13.0 s |
| ElevenLabs `scribe_v2_medical` *(no keyterms, added 2026-12-14)* | 6.6 % (5.1–8.2) | 1.5 % | 8.9 % | 98.6 % | 3.5 / 7.2 s |
| ElevenLabs `scribe_v2` + keyterms | 6.9 % (2.6–14.5) | 4.7 % | 5.9 % | 94.4 % | 3.9 / 8.5 s |
| Groq `whisper-large-v3` + glossary | 11.2 % (8.2–16.0) | 4.5 % | 14.1 % | 95.1 % | — |
| gipformer1.5 + hotwords 2 *(local, today)* | 11.2 % (9.6–13.0) | 2.8 % | 19.1 % | 96.5 % | 0.33 s / utterance |
| Groq `whisper-large-v3-turbo` + glossary | 13.1 % | 5.9 % | 16.3 % | 88.0 % | — |
| PhoWhisper-large + glossary_prev *(local, today)* | 13.7 % | 7.4 % | 15.3 % | 93.0 % | 3.4 s / utterance |
| Groq `whisper-large-v3` | 18.2 % | 2.7 % | 28.1 % | 95.8 % | — |
| Deepgram `nova-3` + keyterms | 20.1 % | 24.6 % | 12.8 % | 92.3 % | 5.2 / 25.6 s |
| Deepgram `nova-3` | 21.0 % | 23.7 % | 20.3 % | 95.8 % | 5.4 / 14.9 s |

Not measured: Gemini `3.8-flash` (HTTP 503 "high demand" on every attempt) and
`gemini-omni-1.2-flash` (HTTP 429 on the free tier). Neither transcribed a single recording.

**Without keyterms (added 2026-12-14).** Same 44 recordings, every engine on its bare model:

| ASR, no keyterms or glossary | WER (95 % CI) | NumER | TermER |
| --- | --- | --- | --- |
| ElevenLabs `scribe_v2_medical` | **6.6 %** (5.1–8.2) | **1.5 %** | **8.9 %** |
| Groq `whisper-large-v3` | 18.2 % (16.2–19.9) | 2.7 % | 28.1 % |
| Deepgram `nova-3` | 21.0 % (18.2–23.8) | 23.7 % | 20.3 % |

Without help, `scribe_v2_medical` makes about a third of the word errors of the other two and
a third to a half of their term errors. The app's keyterms then halve its WER (6.6 → 3.1 %)
and cut its term errors about sixfold (8.9 → 1.5 %); the number errors do not move. The
ranking does not come from the keyterms. Not run end to end.

## SLM screening (157 clean scripts, `eval/slm/run_benchmark.py`)

| Model | Cases OK | Nodule size | e2e TR | p50 / p95 | Cost mean / p95 |
| --- | --- | --- | --- | --- | --- |
| **`gpt-6.1-terra`** | **0.987** | 0.992 | 0.992 | 5.7 / 12.5 s | 123 / 201 ₫ |
| `gpt-6.2-sol` | 0.980 | 0.969 | 0.969 | 8.0 / 23.0 s | 175 / 379 ₫ |
| `gpt-6.2-sol-healthcare` | 0.980 | 0.959 | 0.959 | 7.8 / 23.1 s | 238 / 450 ₫ |
| **`gpt-6-luna`** | 0.968 | 0.974 | 0.949 | **3.2 / 6.6 s** | **14 / 22 ₫** |
| `gpt-5.4-mini` | 0.949 | 0.944 | 0.953 | 3.3 / 6.8 s | 120 / 201 ₫ |
| `gpt-5.6-luna` | 0.930 | 0.919 | 0.915 | 4.4 / 9.7 s | 30 / 51 ₫ |
| `gpt-4.1-mini` | 0.624 | 0.825 | 0.966 | 5.3 / 15.2 s | 48 / 80 ₫ |
| `gpt-5.4-nano` | 0.561 | 0.842 | 0.957 | 3.3 / 10.2 s | 27 / 57 ₫ |
| *ref.* `gemini-3.1-flash-lite` (2026-12-04) | 0.981 | 0.983 | 0.983 | 7.6 / 21.9 s | — |
| *ref.* `qwen3.5:4b` local | 0.834 | 0.897 | 0.936 | 51.5 / 140 s | — |

The `gpt-6.2-astra` models were not run. Their list price is $8 per 1M input tokens, and about
4.3k uncached prompt tokens already cost about 900 ₫ per case: they miss the cost target before
any output. The next three by score (terra, luna, sol) went into the end-to-end grid.

## End to end (38 test cases; E/L/C = edit, latency, cost target met)

Rules + SLM is the app's merge. Columns: edit rate (95 % CI), strict edit rate, cases without a
critical error, latency p95, cost p95, targets met.

| ASR | SLM | Edit rate | Strict | Clean | Lat. p95 | Cost p95 | Met |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **ElevenLabs v2 medical** | **gpt-6-luna** | **2.5 %** [1.2–4.2] | 4.7 % | 28 | 16.1 s | 250 ₫ | **ELC** |
| ElevenLabs v3 | gpt-6-luna | 2.6 % [1.3–4.3] | 5.2 % | 26 | 15.2 s | 248 ₫ | ELC |
| ElevenLabs v2 medical | gpt-6.1-terra | 2.6 % [1.2–4.3] | 4.9 % | 28 | 21.8 s | 414 ₫ | ELC |
| ElevenLabs v3 | gpt-6.1-terra | 2.6 % [1.2–4.2] | 5.1 % | 26 | 21.7 s | 415 ₫ | ELC |
| Gemini 3.1-flash-lite | gpt-6-luna | 3.4 % [1.5–5.8] | 7.4 % | 28 | 23.7 s | 77 ₫ | ELC |
| Gemini 3.1-flash-lite | gpt-6.1-terra | 2.4 % [1.0–4.0] | 4.9 % | 29 | 28.0 s | 256 ₫ | E-C |
| Gemini 3.1-flash-lite | gpt-6.2-sol | 2.2 % [0.9–3.9] | 4.7 % | 30 | 40.4 s | 516 ₫ | E-- |
| gipformer1.5 *(local)* | gpt-6-luna | 5.2 % [2.8–8.0] | 10.2 % | 23 | 9.8 s | 27 ₫ | ELC |
| gipformer1.5 *(local)* | gpt-6.1-terra | 4.2 % [2.5–6.2] | 8.7 % | 22 | 15.7 s | 216 ₫ | ELC |
| Groq whisper-large-v3 + glossary | gpt-6-luna | 5.3 % [2.6–8.7] | 10.0 % | 26 | 15.2 s | 125 ₫ | ELC |
| Deepgram nova-3 + keyterms | gpt-6-luna | 8.1 % [5.2–11.3] | 14.6 % | 14 | 35.5 s | 382 ₫ | --C |
| ElevenLabs v2 medical | rules only | 5.6 % [3.3–8.2] | 11.5 % | 22 | 7.7 s | 229 ₫ | ELC |
| ElevenLabs v3 | rules only | 4.6 % [2.7–6.8] | 9.2 % | 20 | 7.6 s | 229 ₫ | ELC |
| Gemini 3.1-flash-lite | rules only | 4.6 % [2.4–7.0] | 9.1 % | 22 | 18.3 s | 56 ₫ | ELC |
| gipformer1.5 *(local, today's fast mode)* | rules only | 14.8 % [11.0–19.1] | 27.2 % | 11 | 0.6 s | 0 ₫ | -LC |
| *script (perfect ASR)* | gpt-6.1-terra | 0.6 % [0.0–1.7] | 1.5 % | 37 | 13.9 s | 210 ₫ | ELC |
| *script (perfect ASR)* | rules only | 1.6 % [0.1–3.9] | 4.0 % | 34 | — | 0 ₫ | ELC |

`gpt-6.2-sol` is no better than `gpt-6-luna` on any ASR, at 2–3× the latency. Its cost p95 is
456–838 ₫: it meets the cost target only with the local ASR, and the latency target never.
Full grid: `eval/results/e2e/grid-*/e2e_summary*.csv` (git-ignored).

## Rules + SLM vs SLM alone (same transcripts, same SLM answers)

| ASR | SLM | Rules + SLM | SLM alone |
| --- | --- | --- | --- |
| ElevenLabs v2 medical | gpt-6-luna | 2.5 % | 3.2 % |
| ElevenLabs v3 | gpt-6-luna | 2.6 % | 3.1 % |
| ElevenLabs v2 medical | gpt-6.1-terra | 2.6 % | 2.7 % |
| Gemini 3.1-flash-lite | gpt-6.1-terra | 2.4 % | 2.4 % |
| Gemini 3.1-flash-lite | gpt-6.2-sol | 2.2 % | 2.6 % |
| gipformer1.5 | gpt-6-luna | 5.2 % | 5.3 % |
| Groq whisper-large-v3 + glossary | gpt-6.1-terra | 4.7 % | 4.4 % |
| Deepgram nova-3 + keyterms | gpt-6-luna | 8.1 % | 7.4 % |

The differences are 0–0.7 points, inside every CI. The rules help slightly with a good ASR and
hurt slightly with a poor one. On accuracy alone, the rule extraction is not needed once a strong
SLM reads the whole dictation. The ACR scoring (points, TR level, FNA) is a different set of
rules, computed from the ontology, and is not in question.

## Decision (owner)

- **Pick for Part 2 (confirm in the app):** ElevenLabs `scribe_v2_medical` + keyterms, with
  `gpt-6-luna`. ElevenLabs `scribe_v3` + `gpt-6-luna` is the runner-up, within noise of the pick.
- **Rule-based extraction:** the SLM is the only source of the draft's values; the rules stay
  as the fallback when the SLM is off or fails (owner, 2026-12-08; ADR 0011).
- **Round 2 (paid ASR):** not needed to meet the targets.

## Confirmation through the app (Part 2, 2026-12-08)

`eval/e2e/replay_app.py` ran the 38 test recordings through the running app (ADR 0011: `cloud`
mode, `V2R_SLM_SOLE_SOURCE=true`, `gpt-6-luna` effort low). For each case it created a case,
sent the 16 kHz audio over the dictation WebSocket as the browser does, sent `stop`, waited
for the SLM answer and scored the case's `extraction` as above. Latency is from `stop` to
the SLM answer, as the physician waits.

| Pipeline | Edit rate | Strict | Clean | ASR after stop p95 | Lat. p95 | Cost p95 | Met |
| --- | --- | --- | --- | --- | --- | --- | --- |
| App: ElevenLabs v2 medical, then gpt-6-luna alone | **3.7 %** [1.7–6.3] | 8.4 % | 26 | 8.7 s | **16.1 s** (p50 7.3 s) | **~243 ₫** | **ELC** |

- No ASR fallback or SLM error on the 38 cases.
- Cost = ElevenLabs list price for the recording (p95 229 ₫), plus about 14 ₫ for the SLM
  reading from the benchmark. The app does not report the SLM's tokens.
- The edit rate is within noise of the offline "SLM alone" figure (3.2 %), since the OpenAI
  models are not deterministic. One case dominates it: SYN-121 (36 %), where the ASR turned
  the dictated sizes into runs of number words. Offline, the SLM alone also scored 34 % on that
  case, and rules + SLM scored 22 %. Without it, the mean is 2.9 %.
- The physicians' own edit rate on real cases comes from `python -m app.manage edit-rate`
  (finalized cases, per ASR engine and SLM model).

### Rerun with extraction schema 1.3 (2026-12-09)

Schema 1.3 gives the SLM every field of the form (volumes, the nodule's relation, comparison,
post-op; ADR 0011). Same 38 recordings, same app setup, request `onto1.0-99a2729b`:

| Pipeline | Edit rate | Strict | Clean | ASR after stop p95 | Lat. p95 | Cost p95 | Met |
| --- | --- | --- | --- | --- | --- | --- | --- |
| App, schema 1.3 | **3.6 %** [1.3–6.3] | 7.6 % | 28 | 7.0 s | **17.0 s** (p50 8.0 s) | **~243 ₫** | **ELC** |

The edit rate scores the same slots as above, so it is comparable. The new fields, scored
apart against the gold (they were empty under schema 1.2 as sole source):

| Field | Right | Notes |
| --- | --- | --- |
| Lobe volume | 64 / 76 | All 12 misses are ASR: a lost decimal point ("3 chấm 6" → "36"), or numbers as words |
| Nodule volume | 52 / 55 | Same cause |
| Nodule relation ("sát bao giáp", "sát eo") | 15 / 16 | ASR "sát 3 giáp"; F02 (TR4 near the capsule → FNA) now fires |
| Comparison | 3 / 3 in meaning | Word order differs from the gold text |
| Unspecified calcification | 0 false negatives, 2 extra | The ASR dropped "thô" from "vôi hóa thô" |

## Caveats

- **Data:** 44 synthetic recordings of one reader, scored on 38 cases. Real dictation will have
  more ASR errors. The board numbers are estimates until the in-app edit rate (Part 3) is
  measured on real dictation.
- **Edit rate counts the slots both leave empty.** This follows the definition in the design. The
  strict column leaves them out and is about 2× higher; with the pick it is still 4.7 %.
- **Temperature:** the OpenAI models from the 5.x/6.x families refuse `temperature=0`, so their
  answers are not deterministic. One run per pipeline.
- **Latency:** measured from this machine (Vietnam) on free tiers. API ASR runs once after the
  stop on the whole recording (mean 46 s of audio); streaming per utterance during dictation
  would cut that part. Network errors forced retries during the runs; the retried calls are not
  in the latency (the app retries too). Part 2 measures latency through the app.
- **Prices:** checked 2026-12-08. The Gemini 3.1-flash-lite audio price comes from a summary of
  a truncated page: verify it before quoting. ElevenLabs and Deepgram are billed per second.
- **Privacy:** free tiers may keep and review data; only synthetic audio was sent. In a hospital,
  the pick sends patient audio and transcripts to ElevenLabs and OpenAI. That needs the
  hospital's agreement and paid terms that exclude training.
- **Spend:** about 8.8 USD on OpenAI for screening and the grid. The ASR ran on free tiers.

## Reproduce

```bash
uv run --all-extras python eval/slm/run_benchmark.py --api https://api.openai.com/v1 \
    --key-env V2R_OPENAI_API_KEY --reasoning-effort low --models gpt-6-luna gpt-6.1-terra ...
uv run --all-extras python eval/slm/score.py
uv run --all-extras python eval/e2e/asr_api.py --work-dir <bench>/work-app-r2 \
    --only elevenlabs:scribe_v2_medical+keyterms elevenlabs:scribe_v2_medical elevenlabs:scribe_v3+keyterms \
    gemini:gemini-3.1-flash-lite groq:whisper-large-v3+glossary deepgram:nova-3+keyterms ...
<bench>/.venv/Scripts/python eval/asr/score.py --work-dir <bench>/work-app-r2 --out eval/results/e2e/asr
uv run --all-extras python eval/e2e/run_e2e.py --work-dir <bench>/work-app-r2 \
    --asr script gipformer1.5-68m+hotwords2 elevenlabs_scribe_v2_medical+keyterms ... \
    --slm gpt-6-luna --effort low --out eval/results/e2e/grid-gpt-6-luna   # add --slm-only
```
